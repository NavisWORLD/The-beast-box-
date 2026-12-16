"""Owner-only transport for the real durable CosmicApp. Run behind an authenticated TLS reverse proxy on persistent compute.

NOT a Vercel Function. Not a multi-user service. Never binds publicly. Do not
mistake the deterministic reference provider for a pretrained model.
"""
from __future__ import annotations

import argparse
import hmac
import json
import math
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import urllib.parse
import threading
import time

from dataclasses import asdict
from beastbox.cosmic_web import CosmicApp, ProviderProfile
from beastbox.cloud_connections import ConnectionVault, ConnectionError, KEY_ENV, MODELS
from beastbox.cloud_connection_checks import verify_connection
from beastbox.azure_read import AzureReadError, read_owner_text
from beastbox.ollama_models import ModelInventoryUnavailable, fetch_public_models, MODEL_ID
from beastbox.hf_owner_catalog import CatalogUnavailable, OWNER_ID, fetch_owner_models
from beastbox.bio_inputs import bio_event
from beastbox.cst_sensor_preview import compare_sensor_state
from beastbox.engine_growth_report import engine_growth_report
from beastbox.device_observations import normalize_device_observations
from beastbox.durable import DurableRuntime
from beastbox.lived_chain_public import backbone_db_path, public_diary_chain, public_lived_chain
from beastbox.lived_events import CANONICAL_SUBJECT, STALE_MS, ActivationRejected, SampleRejected, host_attachment
from beastbox.lived_prompt import CLIENT_STATE_KEYS
from beastbox.lived_state import LivedStore
from beastbox.background_consolidation import OwnerMemoryLoop
from beastbox.qc67_local import (PINS as QC67_PINS, URL as QC67_URL,
                                  profile as qc67_profile, status as qc67_status)
from beastbox.semantic_retrieval import OfflineSentenceTransformer
from beastbox.tiny_local import LOCAL_URL, compatible_profile, verify_model
from beastbox.rawrphos_local import MODEL as NATIVE_ID, profile as native_profile, status as native_status
from beastbox.rawrphos_experimental_local import profile as experimental_profile, status as experimental_status
from beastbox.rawrphos_hf import (MODEL as HF_NATIVE_MODEL, SPACE_URL as HF_NATIVE_URL,
                                  WEIGHT_SHA as HF_NATIVE_SHA, STEP as HF_NATIVE_STEP,
                                  profile as hosted_native_profile, PrivateSpaceProvider)
from beastbox.chat_jobs import ChatJobs
from beastbox.guest_local import SPARK_LABEL, guest_local_infer, record_guest_spark
from beastbox.growing import growing_infer
from beastbox.private_features import FeatureStore, extract_numeric, make_source, AUDIO_KINDS
from beastbox.cns_model_probe import cns_model_probe
from beastbox.signal_model_probe import signal_model_probe
from beastbox.soul.archive_summary import archive_manifest

MAX_BYTES = 256_000
GET_ALLOW = frozenset({"orbit", "memory", "trace", "provider", "conversation", "storage", "context", "connections", "bio", "chat-job", "observations", "models", "model-inventory", "hf-model-inventory", "engine-growth", "engine-loop", "activation", "sensorium", "onyxx-sensors", "self-learn-export"})
POST_ALLOW = frozenset({"chat", "chat-start", "context", "connections", "bio", "observations", "models", "azure-read", "guest-local", "guest-growing", "cns-model-probe", "signal-model-probe", "activation", "authority", "features", "sensorium"})
_SENSOR_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_SENSOR_FORBIDDEN = frozenset({
    "subject_id", "beast_id", "scope", "image", "images", "transcript", "audio",
    "video", "frames", "pixels", "waveform", "url", "origin", "heartbeat", "feelings",
})


class OwnerBridge:
    def __init__(self, root: Path, token: str):
        # Live routing on by default for the owner bridge: sensors + Rigetti SIMULATED spark -> 12D/42D/54D each turn.
        os.environ.setdefault("BEASTBOX_LIVE_ROUTING", "on")
        os.environ.setdefault("BEASTBOX_FEATURE_DIR", str(Path(root) / "features"))
        if not isinstance(token, str) or len(token) < 32:
            raise ValueError("missing strong bridge token")
        self.token = token
        self.root = root
        # Independent of app inference lock: invalidate any owner model
        # selection admitted before a master stop, even if its catalog query
        # finishes afterward.
        self._stop_lock = threading.Lock()
        self._stop_epoch = 0
        self._control_lock = threading.Lock()
        # Trusted owner service configuration ONLY, never browser JSON or
        # model response. A persistent upgraded checkpoint rejects old-mode
        # readers, so pass the SAME flags into all owner API/runtime surfaces.
        close_flag = os.environ.get("BEASTBOX_CLOSED_LOOP_ENABLED", "no")
        unicode_flag = os.environ.get("BEASTBOX_UNICODE_NFC_ENABLED", "no")
        if close_flag not in {"yes", "no"} or unicode_flag not in {"yes", "no"}:
            raise ValueError("COSMOS closed-loop/Unicode flags must be yes or no")
        self.closed_loop_enabled = close_flag == "yes"
        self.unicode_nfc_enabled = unicode_flag == "yes"
        self.device_memory_enabled = os.environ.get('BEASTBOX_DEVICE_MEMORY_ENABLED') == 'yes'
        self.vault = ConnectionVault(root) if os.environ.get(KEY_ENV) else None
        if self.vault is not None and os.environ.get("BEASTBOX_HF_MODEL_ID"):
            raise ConnectionError("choose either the explicit host HF provider or encrypted BYOK vault")
        # Only a PRELOADED local model directory may enable learned retrieval.
        # No browser input, network download, model switching or silent fallback.
        enabled = os.environ.get("BEASTBOX_SEMANTIC_LOCAL_ENABLED", "no") == "yes"
        model_path = os.environ.get("BEASTBOX_SEMANTIC_LOCAL_MODEL_PATH", "")
        if bool(model_path) != enabled:
            raise ValueError("explicit local semantic flag and installed model path must agree")
        embeddings = OfflineSentenceTransformer(model_path) if enabled else None
        recent_raw = os.environ.get("BEASTBOX_CHAT_RECENT_TURNS", "4")
        if not recent_raw.isascii() or not recent_raw.isdecimal() or not 0 <= int(recent_raw) <= 6:
            raise ValueError("BEASTBOX_CHAT_RECENT_TURNS must be 0..6")
        self.app = CosmicApp(root, provider_secret_resolver=self._resolve_provider_secret if self.vault else None,
                             embedding_provider=embeddings, recent_dialogue_limit=int(recent_raw),
                             closed_loop=self.closed_loop_enabled, unicode_mode=self.unicode_nfc_enabled)
        # A persisted original research model must still be the same real
        # local checkpoint after restart; otherwise refuse stale identity.
        if self.app.profile.model in QC67_PINS and self.app.profile.base_url == QC67_URL:
            if qc67_status(self.app.profile.model)["readiness"] != "INSTALLED_AND_READY":
                raise ValueError("Persisted original QC67 model is not attested on this host")
        self._configure_explicit_local_tiny_provider(root)
        self.local_model_ready = os.environ.get("BEASTBOX_TINY_LOCAL_ENABLED") == "yes"
        self._configure_explicit_hf_provider(root)
        # Opt-in host settings only. No browser-supplied grant or device access.
        self.bio_enabled = os.environ.get("BEASTBOX_BIO_INGEST_ENABLED") == "yes"
        self.cst_preview_enabled = self.bio_enabled and os.environ.get("BEASTBOX_CST_PREVIEW_ENABLED") == "yes"
        self.bio_persist_enabled = self.bio_enabled and os.environ.get("BEASTBOX_BIO_PERSIST_ENABLED") == "yes"
        self.bio_remote_allowed = self.bio_persist_enabled and os.environ.get("BEASTBOX_BIO_REMOTE_ALLOWED") == "yes"
        if self.bio_persist_enabled:
            self.app.authority.grant("sensors")
        # A separate host-only capability: enabling owner device text must
        # never implicitly authorize arbitrary sensor events.
        if self.device_memory_enabled:
            self.app.authority.grant("device_memory")
        self._sensorium_lock = threading.Lock()
        self._lived_sensorium = None
        self.chat_jobs = ChatJobs(lambda payload: self.app.dispatch("POST", "/api/chat", payload))
        # Explicit host flag: recurring, bounded source-index maintenance,
        # never background LLM chat, online gradient steps or autonomous tools.
        loop_flag = os.environ.get("BEASTBOX_OWNER_MEMORY_LOOP_ENABLED", "no")
        if loop_flag not in {"yes", "no"}:
            raise ValueError("BEASTBOX_OWNER_MEMORY_LOOP_ENABLED must be yes or no")
        self.memory_loop = None
        if loop_flag == "yes":
            interval_raw = os.environ.get("BEASTBOX_OWNER_MEMORY_LOOP_SECONDS", "300")
            if (not interval_raw.isascii() or not interval_raw.isdecimal()
                    or not 60 <= int(interval_raw) <= 3600):
                raise ValueError("BEASTBOX_OWNER_MEMORY_LOOP_SECONDS must be 60..3600")
            self.memory_loop = OwnerMemoryLoop(
                root, lock=self.app._lock, interval_seconds=int(interval_raw),
                runtime_factory=lambda local_root: DurableRuntime(
                    local_root, closed_loop=self.closed_loop_enabled,
                    unicode_mode=self.unicode_nfc_enabled,
                ),
            )
            self.memory_loop.start()

    def _resolve_provider_secret(self, profile: ProviderProfile) -> str | None:
        if self.vault is None:
            return None
        if profile.kind == "hf_space" and profile.base_url == HF_NATIVE_URL:
            saved = self.vault.read_host_only("huggingface")
            if saved is None:
                raise ConnectionError("Hugging Face owner credential is unavailable")
            return saved["secret"]
        endpoints = {"huggingface": "https://router.huggingface.co/v1",
                     "ollama_cloud": "https://ollama.com/v1"}
        for name, endpoint in endpoints.items():
            if profile.kind == "compatible" and profile.base_url == endpoint:
                item = self.vault.read_host_only(name)
                if item is None or item["config"]["model"] != profile.model:
                    raise ConnectionError("active model credential is unavailable; select again")
                return item["secret"]
        return None

    def _remote_profile_handoff(self, desired: dict, stop_epoch: int):
        # Slow inventory lookups happen outside this short critical section.
        # No stale model-selection request can restore a cloud grant after
        # the owner pressed master stop.
        with self._stop_lock:
            if stop_epoch != self._stop_epoch:
                raise PermissionError("owner privacy stop invalidated pending model approval")
            allowed = self.app.authority.allowed("cloud")
            self.app.authority.grant("cloud")
            try:
                profile, changed, revoked = self.app._set_profile(desired)
            except Exception:
                if not allowed:
                    self.app.authority.revoke("cloud")
                raise
            self.app.authority.grant("cloud")
            return profile, changed, revoked

    def _guarded_queue_mutation(self, data: dict, observed_epoch: int):
        # A pending resume admitted before master stop must NEVER unstop the
        # durable queue after the owner has revoked current authority.
        with self._stop_lock:
            if observed_epoch != self._stop_epoch:
                return 403, {"error":"Owner privacy stop invalidated pending activation approval"}
            return self.app._activation_request(data)

    def _connection_action(self, data: dict, *, stop_epoch: int | None = None) -> tuple[int, dict]:
        if stop_epoch is None:
            stop_epoch = self._stop_epoch
        if self.vault is None:
            return 503, {"error":"Encrypted owner vault is not provisioned on the durable host"}
        action = data.get("action")
        provider = data.get("provider")
        try:
            if action == "save" and set(data) == {"action","provider","config","secret"}:
                # Changing a selected model ID behind its active profile would
                # invalidate its vault secret binding. Require a safe local
                # handoff first; same-model credential rotation is allowed.
                endpoint = {"huggingface": "https://router.huggingface.co/v1",
                            "ollama_cloud": "https://ollama.com/v1"}.get(provider)
                if (endpoint and (self.app.profile.base_url == endpoint or
                                  (provider == "huggingface" and self.app.profile.kind == "hf_space"))
                        and isinstance(data["config"], dict)
                        and self.app.profile.model != data["config"].get("model")):
                    return 409, {"error": "Switch to local model in Brain Bay before changing an active cloud model ID."}
                return 200, self.vault.save(provider,data["config"],data["secret"])
            if action == "update_model" and set(data) == {"action","provider","model"} and provider in MODELS:
                endpoint = {"huggingface": "https://router.huggingface.co/v1",
                            "ollama_cloud": "https://ollama.com/v1"}[provider]
                if (self.app.profile.kind == "compatible" and self.app.profile.base_url == endpoint
                        or provider == "huggingface" and self.app.profile.kind == "hf_space"):
                    return 409, {"error": "Switch to local model in Brain Bay before editing this active cloud model ID."}
                updated = self.vault.update_model(provider, data["model"])
                return 200, {**updated, "credential_preserved": True,
                             "model_invoked": False, "inference": "NOT_ATTESTED"}
            if action == "remove" and set(data) == {"action","provider"}:
                # If the active model uses a revoked BYOK connection, change to
                # reference and revoke all authority BEFORE discarding its key.
                endpoint = {"huggingface":"https://router.huggingface.co/v1",
                            "ollama_cloud":"https://ollama.com/v1"}.get(provider)
                deactivated = bool(endpoint and (self.app.profile.base_url == endpoint or
                    (provider == "huggingface" and self.app.profile.kind == "hf_space")))
                if deactivated:
                    self.app._set_profile({"kind":"reference"})
                result = self.vault.remove(provider)
                return 200, {**result,"active_model_deactivated":deactivated}
            if action == "test" and set(data) == {"action","provider"}:
                saved = self.vault.read_host_only(provider)
                if saved is None:
                    return 404, {"error":"connection not configured"}
                return 200, verify_connection(provider,saved)
            if action == "activate" and set(data) == {"action","provider","spend_approved"} and provider in MODELS and data["spend_approved"] is True:
                saved = self.vault.read_host_only(provider)
                if saved is None:
                    return 404, {"error":"connection not configured"}
                endpoint = {"huggingface":"https://router.huggingface.co/v1",
                            "ollama_cloud":"https://ollama.com/v1"}[provider]
                if provider == "ollama_cloud" and saved["config"]["model"].endswith("-cloud"):
                    return 400, {"error": "Direct Ollama API model IDs must match the public direct inventory (for example gpt-oss:120b, without -cloud). Switch to local, then update your saved model ID without replacing your encrypted key."}
                # Explicit owner selection grants this one remote-model
                # operation; the handoff itself revokes previous grants.
                desired = {"kind":"compatible","model":saved["config"]["model"],
                           "base_url":endpoint,"allow_remote":True,"api_key_env":None}
                profile,changed,revoked = self._remote_profile_handoff(desired, stop_epoch)
                return 200, {"selected":provider,"model":profile.model,
                             "brain_changed":changed,"authority_revoked":revoked,
                             "cloud_grant":"EXPLICIT_OWNER_SELECTION",
                             "inference":"NOT_ATTESTED_UNTIL_REAL_CHAT"}
        except PermissionError:
            return 403, {"error":"Owner stop invalidated pending cloud approval; select explicitly again"}
        except (ValueError, TypeError, KeyError):
            return 400, {"error":"connection request rejected; no secret was returned"}
        return 400, {"error":"unsupported connection action"}

    def _configure_explicit_local_tiny_provider(self, root: Path) -> None:
        """Explicit host-owned CPU model, never a browser-requested model swap."""
        requested = ProviderProfile.from_dict(compatible_profile())
        if os.environ.get("BEASTBOX_TINY_LOCAL_ENABLED") != "yes":
            if self.app.profile == requested:
                raise ValueError("previous tiny model profile requires a running local model host")
            return
        if os.environ.get("BEASTBOX_HF_MODEL_ID"):
            raise ValueError("choose either the local tiny model or a billed HF host provider")
        # Check actual weights even if an existing profile is already selected.
        verify_model()
        if (self.app.profile != requested and self.app.profile.kind != "reference"
                and not self.app.profile.remote and self.app.profile.model != NATIVE_ID
                and not (self.app.profile.model in QC67_PINS
                         and self.app.profile.base_url == QC67_URL)):
            raise ValueError("refusing to overwrite a previously selected Beast Box brain")
        # This health request cannot leave this host. Launch happens before
        # OwnerBridge in the opt-in image's entrypoint, never from HTTP input.
        import urllib.request
        from beastbox.providers import _local_opener
        try:
            with _local_opener().open(LOCAL_URL + "/models", timeout=5) as reply:
                if reply.status != 200:
                    raise ValueError("local tiny inference process is not ready")
        except (OSError, ValueError) as exc:
            raise ValueError("local tiny inference process is not ready") from exc
        if self.app.profile.kind == "reference":
            self.app._set_profile(compatible_profile())
        # An owner-selected remote profile survives restart, but its cloud
        # authority does NOT. The local model remains available to select.

    def _configure_explicit_hf_provider(self, root: Path) -> None:
        """Owner-approved one-model HF setup on the durable host; never silently swap a profile."""
        model = os.environ.get("BEASTBOX_HF_MODEL_ID", "").strip()
        if not model:
            return
        if os.environ.get("BEASTBOX_HF_BILLING_APPROVED") != "yes":
            raise ValueError("Hugging Face model requires explicit host-side billing approval")
        token = os.environ.get("HF_TOKEN", "")
        if len(token) < 20 or any(char in token for char in "\r\n"):
            raise ValueError("HF_TOKEN missing or invalid on the persistent host")
        if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?::[A-Za-z0-9_.-]+)?", model) is None:
            raise ValueError("invalid Hugging Face model ID")
        requested = ProviderProfile.from_dict({
            "kind": "compatible",
            "model": model,
            "base_url": "https://router.huggingface.co/v1",
            "allow_remote": True,
            "api_key_env": "HF_TOKEN",
        })
        if (root / "cosmic-provider.json").exists():
            if self.app.profile != requested:
                raise ValueError("refusing to overwrite an existing Beast Box provider profile")
        else:
            self.app.authority.grant("cloud")
            self.app._set_profile(asdict(requested))
        # Explicit host approval is required again after every restart. A
        # model handoff in CosmicApp revokes all previous authority.
        self.app.authority.grant("cloud")

    def _azure_read_action(self, data: dict) -> tuple[int, dict]:
        """One explicit owner-approved text read. No ambient chat retrieval."""
        if self.vault is None:
            return 503, {"error": "Encrypted Azure credential vault unavailable"}
        if (set(data) != {"blob_name", "read_confirmed"}
                or data.get("read_confirmed") is not True):
            return 400, {"error": "Explicit Azure document read confirmation required"}
        saved = self.vault.read_host_only("azure_blob")
        if saved is None:
            return 404, {"error": "Azure Blob connection not configured"}
        try:
            return 200, read_owner_text(saved, data["blob_name"])
        except AzureReadError as exc:
            return 400, {"error": str(exc)}

    def _model_catalog(self) -> dict:
        """Expose only installed local and encrypted configured model choices."""
        choices = []
        if self.local_model_ready:
            choices.append({
                "choice": "local",
                "model": compatible_profile()["model"],
                "kind": "local",
                "configured": True,
                "requires_spend_approval": False,
                "readiness": "LOCAL_WEIGHTS_AND_LOOPBACK_VERIFIED",
            })
        choices.append(native_status())
        choices.append(experimental_status())
        choices.append(qc67_status("qc67-phos"))
        choices.append(qc67_status("qc67-samgo"))
        listed = self.vault.list_public()["connections"] if self.vault is not None else []
        hf_configured = any(row["provider"] == "huggingface" and row["configured"] for row in listed)
        choices.append({"choice": "rawrphos_hf", "model": HF_NATIVE_MODEL,
                        "label": "RAWRPHØS Native 12K — Private HF ZeroGPU", "kind": "remote",
                        "configured": bool(hf_configured), "requires_spend_approval": True,
                        "readiness": "PRIVATE_SPACE_REQUIRES_OWNER_ATTESTATION" if hf_configured
                                     else "HF_OWNER_CREDENTIAL_NOT_CONFIGURED",
                        "loaded_step": HF_NATIVE_STEP if hf_configured else None})
        if self.vault is not None:
            for item in listed:
                if item["provider"] in MODELS and item["configured"]:
                    choices.append({
                        "choice": item["provider"],
                        "model": item["config"]["model"],
                        "kind": "remote",
                        "configured": True,
                        "requires_spend_approval": True,
                        "readiness": "CREDENTIAL_CONFIGURED_INFERENCE_NOT_ATTESTED",
                    })
        profile = self.app.profile
        native = next(item for item in choices if item["choice"] == "rawrphos_native")
        experimental = next(item for item in choices if item["choice"] == "rawrphos_native_18k_experimental")
        return {
            "active": {"model": profile.model, "kind": profile.kind,
                       "remote": profile.remote,
                       "loaded_step": (HF_NATIVE_STEP if profile.kind == "hf_space"
                                       else experimental["loaded_step"] if profile.base_url == experimental_profile()["base_url"]
                                       else native["loaded_step"]) if profile.model == NATIVE_ID else None,
                       "experimental": profile.base_url == experimental_profile()["base_url"]},
            "remote_grant_active": profile.remote and self.app.authority.allowed("cloud"),
            "reapproval_required": profile.remote and not self.app.authority.allowed("cloud"),
            "choices": choices,
            "inference_attested": False,
            "no_automatic_fallback": True,
        }

    def _model_action(self, data: dict, *, stop_epoch: int | None = None) -> tuple[int, dict]:
        """Owner-initiated model swap without replacing memory or authority."""
        if stop_epoch is None:
            stop_epoch = self._stop_epoch
        choice = data.get("choice")
        if choice == "local" and set(data) == {"choice"}:
            if not self.local_model_ready:
                return 503, {"error": "Verified local model is unavailable on this host"}
            # Recheck loopback before committing the profile. No paid inference.
            from beastbox.providers import _local_opener
            try:
                with _local_opener().open(LOCAL_URL + "/models", timeout=5) as reply:
                    if reply.status != 200:
                        raise ValueError("local provider not ready")
            except (OSError, ValueError):
                return 503, {"error": "Verified local model readiness failed; selection unchanged"}
            profile, changed, revoked = self.app._set_profile(compatible_profile())
            return 200, {
                "selected": "local", "model": profile.model,
                "brain_changed": changed, "authority_revoked": revoked,
                "no_paid_inference": True, "inference": "NOT_ATTESTED_UNTIL_REAL_CHAT",
                "substrate": "EXISTING_DURABLE_STATE",
            }
        if choice in {"qc67_phos", "qc67_samgo"} and set(data) == {"choice"}:
            model = "qc67-phos" if choice == "qc67_phos" else "qc67-samgo"
            checked = qc67_status(model)
            if checked["readiness"] != "INSTALLED_AND_READY":
                return 503, {"error": "Original QC67 model unavailable: " +
                             checked["readiness"] + "; prior brain retained"}
            profile, changed, revoked = self.app._set_profile(qc67_profile(model))
            return 200, {
                "selected": choice, "model": model,
                "checkpoint_sha256": checked["checkpoint_sha256"],
                "origin": checked["origin"], "experimental": True,
                "brain_changed": changed, "authority_revoked": revoked,
                "no_paid_inference": True,
                "inference": "ORIGINAL_CPU_FORWARD_VERIFIED_CHAT_QUALITY_UNPROVEN",
                "substrate": "EXISTING_DURABLE_STATE",
            }
        if (choice == "rawrphos_hf" and set(data) == {"choice", "spend_approved"}
                and data["spend_approved"] is True):
            if self.vault is None:
                return 503, {"error": "Encrypted owner vault is required for the private Hugging Face Space"}
            saved = self.vault.read_host_only("huggingface")
            if saved is None:
                return 404, {"error": "Save an owner Hugging Face token in Connections first"}
            remote = PrivateSpaceProvider(api_key=saved["secret"])
            try:
                remote.attest()
            except Exception:
                return 503, {"error": "Private RAWRPHØS Space identity unavailable; selection unchanged"}
            try:
                profile, changed, revoked = self._remote_profile_handoff(
                    hosted_native_profile(), stop_epoch)
            except PermissionError:
                return 403, {"error": "Owner stop invalidated pending RAWRPHØS approval; select explicitly again"}
            except (ValueError, ConnectionError):
                return 503, {"error": "Private RAWRPHØS provider unavailable; selection unchanged"}
            return 200, {"selected": "rawrphos_hf", "model": profile.model,
                         "loaded_step": HF_NATIVE_STEP, "checkpoint_sha256": HF_NATIVE_SHA,
                         "brain_changed": changed, "authority_revoked": revoked,
                         "cloud_grant": "EXPLICIT_OWNER_SELECTION",
                         "inference": "HOSTED_IDENTITY_ATTESTED_CHAT_NOT_YET_COMPLETED",
                         "substrate": "EXISTING_DURABLE_STATE"}
        if choice == "rawrphos_native_18k_experimental" and set(data) == {"choice"}:
            ready = experimental_status()
            if ready["readiness"] != "INSTALLED_AND_READY":
                return 503, {"error": "Experimental RAWRPHØS unavailable: " + ready["readiness"] +
                             ". Selection unchanged; no automatic fallback."}
            profile, changed, revoked = self.app._set_profile(experimental_profile())
            return 200, {"selected": "rawrphos_native_18k_experimental", "model": profile.model,
                         "loaded_step": ready["loaded_step"],
                         "checkpoint_sha256": ready["checkpoint_sha256"],
                         "experimental": True, "promotion_checks_pass": False,
                         "brain_changed": changed, "authority_revoked": revoked,
                         "no_paid_inference": True, "inference": "NOT_ATTESTED_UNTIL_REAL_CHAT",
                         "substrate": "EXISTING_DURABLE_STATE"}
        if choice == "rawrphos_native" and set(data) == {"choice"}:
            ready = native_status()
            if ready["readiness"] != "INSTALLED_AND_READY":
                return 503, {"error": "RAWRPHØS unavailable: " + ready["readiness"] +
                             ". Selection unchanged; no automatic fallback."}
            profile, changed, revoked = self.app._set_profile(native_profile())
            return 200, {"selected": "rawrphos_native", "model": profile.model,
                         "loaded_step": ready["loaded_step"],
                         "checkpoint_sha256": ready["checkpoint_sha256"],
                         "brain_changed": changed, "authority_revoked": revoked,
                         "no_paid_inference": True, "inference": "NOT_ATTESTED_UNTIL_REAL_CHAT",
                         "substrate": "EXISTING_DURABLE_STATE"}
        if (choice == "huggingface" and set(data) == {"choice", "model", "spend_approved"}
                and data["spend_approved"] is True):
            requested = data["model"]
            if not isinstance(requested, str) or OWNER_ID.fullmatch(requested) is None:
                return 400, {"error": "Select a published owner Hugging Face model ID"}
            if self.vault is None:
                return 503, {"error": "Encrypted owner vault is unavailable"}
            saved = self.vault.read_host_only("huggingface")
            if saved is None:
                return 404, {"error": "Owner Hugging Face credential is not configured"}
            if (self.app.profile.kind == "compatible"
                    and self.app.profile.base_url == "https://router.huggingface.co/v1"
                    and self.app.profile.model != requested):
                return 409, {"error": "Switch to local model before changing the active Hugging Face model"}
            try:
                listed = fetch_owner_models()
            except CatalogUnavailable:
                return 503, {"error": "Owner Hugging Face inventory unavailable; selection unchanged"}
            match = next((row for row in listed["models"] if row["id"] == requested), None)
            if not match:
                return 409, {"error": "Requested model is absent from the verified public owner inventory"}
            if match["router_candidate"] is not True:
                return 409, {"error": "Research model requires a separately verified compatible serving adapter"}
            previous = saved["config"]["model"]
            prior_grant = self.app.authority.allowed("cloud")
            if previous != requested:
                try:
                    self.vault.update_model("huggingface", requested)
                except (ConnectionError, ValueError):
                    return 400, {"error": "Encrypted model metadata update failed; selection unchanged"}
            try:
                code, result = self._connection_action({
                    "action": "activate", "provider": "huggingface", "spend_approved": True
                }, stop_epoch=stop_epoch)
                if code != 200:
                    raise ValueError("model activation failed")
            except (ValueError, OSError, ConnectionError):
                if previous != requested:
                    self.vault.update_model("huggingface", previous)
                if not prior_grant:
                    self.app.authority.revoke("cloud")
                return 503, {"error": "Hugging Face model handoff failed; previous profile retained"}
            return 200, {**result, "catalog": "PUBLIC_OWNER_MODEL_ROUTER_CANDIDATE",
                         "account_access_verified": False, "credential_preserved": True,
                         "inference": "NOT_ATTESTED_UNTIL_REAL_CHAT",
                         "substrate": "EXISTING_DURABLE_STATE"}
        if (choice == "ollama_cloud" and set(data) == {"choice", "model", "spend_approved"}
                and data["spend_approved"] is True):
            # Model selection is a single owner-initiated, read-only inventory
            # check followed by a host-only vault model update and a handoff.
            # No chat/inference happens on this route. Caller holds the app lock
            # and run_when_idle, so a pending chat cannot switch brains midway.
            requested = data["model"]
            if not isinstance(requested, str) or MODEL_ID.fullmatch(requested) is None or requested.endswith("-cloud"):
                return 400, {"error": "Choose a canonical Ollama direct API model ID"}
            if self.vault is None:
                return 503, {"error": "Encrypted owner vault is unavailable"}
            saved = self.vault.read_host_only("ollama_cloud")
            if saved is None:
                return 404, {"error": "Ollama Cloud credential is not configured"}
            try:
                available = fetch_public_models()
            except ModelInventoryUnavailable:
                return 503, {"error": "Public Ollama inventory unavailable; no profile or credential changed"}
            if requested not in available:
                return 409, {"error": "Model is absent from Ollama's public direct API inventory; selection unchanged"}
            previous = saved["config"]["model"]
            prior_grant = self.app.authority.allowed("cloud")
            if previous != requested:
                try:
                    self.vault.update_model("ollama_cloud", requested)
                except (ConnectionError, ValueError):
                    return 400, {"error": "Encrypted model metadata update failed; selection unchanged"}
            try:
                status, result = self._connection_action({
                    "action": "activate", "provider": "ollama_cloud", "spend_approved": True
                }, stop_epoch=stop_epoch)
                if status != 200:
                    raise ValueError("model activation failed")
            except (ValueError, OSError, ConnectionError):
                # Restore the old secret-model binding if handoff does not succeed.
                # Never report success or automatically retry billable inference.
                if previous != requested:
                    self.vault.update_model("ollama_cloud", previous)
                if not prior_grant:
                    self.app.authority.revoke("cloud")
                return 503, {"error": "Model handoff not completed; previous profile retained"}
            return 200, {**result, "credential_preserved": True,
                         "inventory": "PUBLIC_ID_LISTED_ACCOUNT_ACCESS_UNVERIFIED",
                         "substrate": "EXISTING_DURABLE_STATE"}
        if (choice in MODELS and set(data) == {"choice", "spend_approved"}
                and data["spend_approved"] is True):
            status, result = self._connection_action({
                "action": "activate", "provider": choice, "spend_approved": True,
            }, stop_epoch=stop_epoch)
            return status, result
        return 400, {"error": "Choose a configured model and approve remote usage explicitly"}

    def _observation_action(self, data: dict) -> tuple[int, dict]:
        """Persist *only* explicitly selected, bounded, unverified device text."""
        if not self.device_memory_enabled:
            return 503, {"error": "Owner device memory is disabled on the durable host"}
        try:
            text, metadata = normalize_device_observations(data)
        except (ValueError, TypeError, KeyError):
            return 400, {"error": "invalid, stale or unconsented device observations"}
        # A stored record is retrievable by future models: no guarantee of
        # exclusion when the owner later selects a remote model.
        with self.app._lock:
            # Admission is serialized with master stop. An already admitted
            # write may finish, but new work cannot pass after revocation.
            with self._stop_lock:
                if not self.app.authority.allowed("device_memory"):
                    return 403, {"error": "Owner device-memory authority revoked; trusted host reapproval required"}
            runtime = DurableRuntime(
                self.root, closed_loop=self.closed_loop_enabled,
                unicode_mode=self.unicode_nfc_enabled,
            )
            try:
                receipt = runtime.store_external_memory(
                    text, kind="device_observation", metadata=metadata
                )
            finally:
                runtime.close()
        return 200, {
            "persisted": True, "model_invoked": False,
            "raw_media_transmitted": False, "source_verified": False,
            "memory_id": receipt["memory_id"],
            "checkpoint_sha256": receipt["checkpoint"]["sha256"],
            "text_sha256": receipt["text_sha256"],
        }

    def _features_action(self, data: dict) -> tuple[int, dict]:
        return _features_action_impl(data)

    def _bio_action(self, data: dict) -> tuple[int, dict]:
        """Process only owner-consented numerical summaries; never access devices."""
        if not self.bio_enabled:
            return 503, {"error": "Bio input is disabled on the persistent host"}
        action = data.get("action")
        base_fields = {"action", "source", "consent", "readings"}
        if action == "preview":
            if set(data) != base_fields:
                return 400, {"error": "unsupported bio request"}
        elif action == "cst_preview":
            if set(data) != base_fields | {"compare_confirmed"} or data.get("compare_confirmed") is not True:
                return 400, {"error": "Separate owner approval required for isolated CST preview"}
            if not self.cst_preview_enabled:
                return 503, {"error": "Isolated CST comparison is disabled on this host"}
        elif action == "persist":
            if set(data) not in (base_fields | {"persist_confirmed"},
                                 base_fields | {"persist_confirmed", "remote_share_confirmed"}):
                return 400, {"error": "unsupported bio request"}
        else:
            return 400, {"error": "unsupported bio action"}
        try:
            event = bio_event(readings=data["readings"], source=data["source"],
                              consent=data["consent"])
        except (ValueError, TypeError, KeyError):
            return 400, {"error": "invalid, out-of-range, or unconsented bio measurements"}
        if action == "cst_preview":
            try:
                return 200, compare_sensor_state(event)
            except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                return 400, {"error": "Sensor-state comparison rejected invalid event"}
        if action == "preview":
            return 200, {"event": event, "persisted": False, "model_invoked": False,
                         "raw_media_transmitted": False, "source_verified": False}
        if not self.bio_persist_enabled or data.get("persist_confirmed") is not True:
            return 403, {"error": "Explicit host retention approval and owner confirmation required"}
        # Keep remote-provider selection, permission checks and durable dispatch
        # atomic with BYOK activation. Without this lock, another request could
        # select a remote model between the sharing check and inference.
        with self.app._lock:
            if self.app.profile.remote and (
                not self.bio_remote_allowed or data.get("remote_share_confirmed") is not True
            ):
                return 403, {"error": "Remote bio sharing requires separate explicit approval"}
            if not self.app.authority.allowed("sensors"):
                return 403, {"error": "Sensor authority revoked; no bio data persisted"}
            status, result = self.app.dispatch(
                "POST", "/api/event", {"modality": "sensor", "event": event}
            )
        if status != 200:
            return status, {"error": result.get("error", "Bio event processing failed")}
        return 200, {"persisted": True, "model_invoked": True, "raw_media_transmitted": False,
                     "source_verified": False, "event_sha256": result["result"]["event"]["sha256"],
                     "system_id": result["runtime"]["system_id"],
                     "checkpoint_sha256": result["runtime"]["checkpoint_sha256"]}

    def _sensor_view(self, snap: dict) -> dict:
        return {
            "schema": "lived-snapshot-public-v1",
            "subject_id": snap["subject_id"],
            "scope": snap["scope"],
            "basis": snap["basis"],
            "sequence": snap["sequence"],
            "state_sha256": snap["state_sha256"],
            "chain_head": snap["chain_head"],
        }

    def _sensor_receipt(self, receipt: dict) -> dict:
        keep = ("schema", "status", "code", "event_id", "sequence", "previous", "chain_head", "state_sha256", "subject_id", "scope", "kind")
        return {key: receipt[key] for key in keep if key in receipt}

    def _open_sensorium(self):
        origin = os.environ.get("BEASTBOX_LIVED_ORIGIN_COMMITMENT", "")
        prior = os.environ.get("BEASTBOX_LIVED_PRIOR_HEAD", "")
        try:
            attachment = host_attachment(origin, prior)
        except ActivationRejected:
            return None
        if attachment is None:
            return None
        if self._lived_sensorium is not None:
            return self._lived_sensorium
        # open() validates again. The checked attachment carries initial_state_kind,
        # which is not an input field, so pass only the host fields.
        raw = {key: attachment[key] for key in (
            "schema", "subject_id", "scope", "basis", "origin_commitment", "prior_head", "verified",
        )}
        path = backbone_db_path(self.root)
        self._lived_sensorium = LivedStore.open(path, raw)
        return self._lived_sensorium

    def _sensorium_action(self, data):
        """Admit derived numbers. The browser does not choose the subject. No model, no QPU."""
        origin = os.environ.get("BEASTBOX_LIVED_ORIGIN_COMMITMENT", "")
        prior = os.environ.get("BEASTBOX_LIVED_PRIOR_HEAD", "")
        try:
            attachment = host_attachment(origin, prior)
        except ActivationRejected:
            return 503, {"enabled": True, "admitted": False, "configured": False, "model_invoked": False, "qpu_invoked": False, "error": "attachment"}
        quiet = {"enabled": False, "admitted": False, "model_invoked": False, "qpu_invoked": False}
        if attachment is None:
            return 200, quiet
        if data is None:
            path = backbone_db_path(self.root)
            if self._lived_sensorium is None and not path.exists():
                return 200, {"enabled": True, "admitted": False, "model_invoked": False, "qpu_invoked": False, "snapshot": None}
            store = self._open_sensorium()
            if store is None:
                return 503, {"enabled": True, "admitted": False, "configured": False, "model_invoked": False, "qpu_invoked": False, "error": "attachment"}
            snap = store.read_lived_snapshot(store.scope)
            return 200, {"enabled": True, "admitted": False, "model_invoked": False, "qpu_invoked": False, "snapshot": self._sensor_view(snap)}
        if not isinstance(data, dict) or set(data) & _SENSOR_FORBIDDEN:
            return 400, {"enabled": True, "admitted": False, "model_invoked": False, "qpu_invoked": False, "error": "rejected"}
        if data.get("retention_consent") is not True:
            return 400, {"enabled": True, "admitted": False, "model_invoked": False, "qpu_invoked": False, "error": "consent"}
        # Reject a measured pulse that did not come from a fingertip or a wearable
        # before the store exists, so a camera reading never starts a chain.
        early = data.get("samples")
        if isinstance(early, list):
            for raw in early:
                channels = raw.get("channels") if isinstance(raw, dict) else None
                pulse = channels.get("pulse_bpm") if isinstance(channels, dict) else None
                if isinstance(pulse, dict) and pulse.get("status") == "present" and pulse.get("source") not in {"fingertip_ppg", "wearable_ppg"}:
                    return 422, {"enabled": True, "admitted": False, "model_invoked": False, "qpu_invoked": False, "error": "camera_pulse"}
        try:
            store = self._open_sensorium()
        except ActivationRejected:
            return 503, {"enabled": True, "admitted": False, "configured": False, "model_invoked": False, "qpu_invoked": False, "error": "attachment"}
        if store is None:
            return 200, quiet
        now_ms = int(time.time() * 1000)
        refused = {"enabled": True, "admitted": False, "model_invoked": False, "qpu_invoked": False}
        if data.get("schema") == "sensor-feed-off-v1":
            allowed = {"schema", "retention_consent", "session_id", "consent_epoch"}
            session_id = data.get("session_id")
            epoch = data.get("consent_epoch")
            if set(data) != allowed or not isinstance(session_id, str) or not _SENSOR_ID.fullmatch(session_id) or type(epoch) is not int or epoch < 0:
                return 400, {**refused, "error": "invalid"}
            try:
                with self._sensorium_lock:
                    receipt = store.revoke_feed(session_id=session_id, consent_epoch=epoch, now_ms=now_ms)
                    snap = store.read_lived_snapshot(store.scope)
            except SampleRejected as exc:
                return 422, {**refused, "error": exc.code}
            return 200, {"enabled": True, "admitted": True, "model_invoked": False, "qpu_invoked": False, "receipts": [self._sensor_receipt(receipt)], "snapshot": self._sensor_view(snap)}
        samples = data.get("samples")
        if data.get("schema") != "sensor-batch-v1" or not isinstance(samples, list) or not samples or len(samples) > 32:
            return 400, {**refused, "error": "invalid"}
        first = samples[0] if isinstance(samples[0], dict) else {}
        if str(data.get("nonce")) != str(first.get("source_seq")):
            return 400, {**refused, "error": "nonce"}
        previous = None
        for raw in samples:
            if not isinstance(raw, dict) or type(raw.get("source_seq")) is not int:
                return 400, {**refused, "error": "invalid"}
            if previous is not None and raw["source_seq"] <= previous:
                return 400, {**refused, "error": "reordered"}
            previous = raw["source_seq"]
        receipts = []
        try:
            with self._sensorium_lock:
                for raw in samples:
                    captured = raw.get("captured_at_ms")
                    admit_now = now_ms
                    if type(captured) is int and now_ms < captured <= now_ms + 2000:
                        admit_now = captured
                    receipts.append(self._sensor_receipt(store.admit_sensor(raw, now_ms=admit_now)))
                snap = store.read_lived_snapshot(store.scope)
        except SampleRejected as exc:
            return 422, {**refused, "error": exc.code, "receipts": receipts}
        return 200, {"enabled": True, "admitted": True, "model_invoked": False, "qpu_invoked": False, "receipts": receipts, "snapshot": self._sensor_view(snap)}

    def _onyxx_sensors_action(self):
        """Read the latest fresh, consented browser numbers for the Onyxx cycle."""
        if self._lived_sensorium is None and not backbone_db_path(self.root).exists():
            return 200, {"enabled": True, "fresh": False, "reason": "no_sensor_history",
                         "summary": None, "model_invoked": False, "qpu_invoked": False}
        try:
            store = self._open_sensorium()
            if store is None:
                return 200, {"enabled": False, "fresh": False, "reason": "not_configured",
                             "summary": None, "model_invoked": False, "qpu_invoked": False}
            events = store.events()
        except Exception:
            return 503, {"enabled": True, "fresh": False, "reason": "sensor_store_unavailable",
                         "summary": None, "model_invoked": False, "qpu_invoked": False}
        latest = next((event for event in reversed(events)
                       if isinstance(event, dict) and event.get("kind") == "sensor"), None)
        if latest is None:
            return 200, {"enabled": True, "fresh": False, "reason": "no_sensor_sample",
                         "summary": None, "model_invoked": False, "qpu_invoked": False}
        sample = latest.get("sample")
        if not isinstance(sample, dict):
            return 200, {"enabled": True, "fresh": False, "reason": "invalid_sensor_sample",
                         "summary": None, "model_invoked": False, "qpu_invoked": False}
        session_id = sample.get("session_id")
        epoch = sample.get("consent_epoch")
        captured = sample.get("captured_at_ms")
        now_ms = int(time.time() * 1000)
        age_ms = now_ms - captured if type(captured) is int else None
        revoked = any(
            isinstance(event, dict) and event.get("kind") == "feed_off"
            and event.get("session_id") == session_id
            and event.get("consent_epoch") == epoch
            and type(event.get("sequence")) is int
            and event["sequence"] > int(latest.get("sequence", 0))
            for event in events
        )
        if revoked:
            reason = "consent_revoked"
        elif age_ms is None or age_ms < 0 or age_ms > STALE_MS:
            reason = "stale_or_invalid_timestamp"
        else:
            reason = "fresh"
        if reason != "fresh":
            return 200, {"enabled": True, "fresh": False, "reason": reason,
                         "age_ms": age_ms, "sequence": latest.get("sequence"),
                         "summary": None, "model_invoked": False, "qpu_invoked": False}
        channels = sample.get("channels") if isinstance(sample.get("channels"), dict) else {}

        def measured(name):
            item = channels.get(name)
            if not isinstance(item, dict) or item.get("label") != "MEASURED" or item.get("status") != "present":
                return None
            value = item.get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                return None
            return round(float(value), 2)

        sight_values = {}
        for source, target in (("brightness", "brightness"), ("hue", "hue"),
                               ("frame_motion", "motion")):
            value = measured(source)
            if value is not None:
                sight_values[target] = value
        sound_values = {}
        loudness = measured("sound")
        if loudness is not None:
            sound_values["loudness"] = loudness
        sight = {"label": "MEASURED", **sight_values} if sight_values else None
        sound = {"label": "MEASURED", **sound_values} if sound_values else None
        summary = {
            "schema": "beastbox-onyxx-sensors-v1",
            "sight": sight,
            "sound": sound,
            "world": None,
            "optin": {"sight": sight is not None, "sound": sound is not None,
                      "seq": int(sample.get("source_seq", 0))},
        }
        fresh = sight is not None or sound is not None
        return 200, {"enabled": True, "fresh": fresh,
                     "reason": "fresh" if fresh else "no_measured_channels",
                     "captured_at_ms": captured, "age_ms": age_ms,
                     "sequence": latest.get("sequence"), "summary": summary if fresh else None,
                     "raw_media_returned": False, "model_invoked": False, "qpu_invoked": False}

    def _export_key_ok(self, method: str, path: str, auth: str) -> bool:
        """Dedicated self-learn export key (2026-11-19 transport fix).

        ZEREF_SELF_LEARN_EXPORT_KEY is a separate random value the owner places on this service and
        in the round workflow's ZEREF_SELF_LEARN_EXPORT_TOKEN secret. It opens exactly one route,
        GET /api/self-learn-export (already-scrubbed candidates), and nothing else. It is not a
        GitHub token and never equals the owner bridge token. Unset or short = off."""
        key = os.environ.get("ZEREF_SELF_LEARN_EXPORT_KEY", "")
        if method != "GET" or len(key) < 32 or key == self.token:
            return False
        if urllib.parse.urlsplit(path).path != "/api/self-learn-export":
            return False
        return hmac.compare_digest(auth.encode("utf-8", errors="replace"), ("Bearer " + key).encode("utf-8"))

    def _self_learn_export(self, parsed):
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        since = 0
        if "since_id" in query:
            if set(query) != {"since_id"} or len(query["since_id"]) != 1:
                return 400, {"error": "invalid self-learn export query"}
            try:
                since = int(query["since_id"][0])
            except ValueError:
                return 400, {"error": "invalid self-learn export query"}
            if since < 0:
                return 400, {"error": "invalid self-learn export query"}
        elif query:
            return 400, {"error": "invalid self-learn export query"}
        from beastbox import self_learn
        return 200, self_learn.export_payload(self.root, since_id=since)

    def dispatch(self, method: str, path: str, auth: str, body: bytes = b""):
        if self._export_key_ok(method, path, auth):
            parsed = urllib.parse.urlsplit(path)
            if parsed.fragment:
                return 404, {"error": "unsupported route"}
            return self._self_learn_export(parsed)
        if not hmac.compare_digest(
            auth.encode("utf-8", errors="replace"),
            ("Bearer " + self.token).encode("utf-8")
        ):
            return 401, {"error": "unauthorized"}
        parsed = urllib.parse.urlsplit(path)
        if parsed.fragment or (parsed.query and not (method == "GET" and parsed.path in ("/api/chat-job", "/api/self-learn-export"))):
            return 404, {"error": "unsupported route"}
        if not parsed.path.startswith("/api/"):
            return 404, {"error": "unsupported route"}
        name = parsed.path.removeprefix("/api/")
        request_stop_epoch = self._stop_epoch
        allowed = GET_ALLOW if method == "GET" else POST_ALLOW if method == "POST" else frozenset()
        if name not in allowed:
            return 404, {"error": "unsupported route"}
        if name == "sensorium" and method == "GET":
            return self._sensorium_action(None)
        if name == "onyxx-sensors" and method == "GET":
            return self._onyxx_sensors_action()
        if name == "activation" and method == "GET":
            # Separate status connection: never wait for an in-flight model.
            engine = self.app._activation()
            try:
                return 200, {**engine.status(), "tasks": engine.tasks(limit=30)}
            finally:
                engine.close()
        if name == "engine-loop" and method == "GET":
            if self.memory_loop is None:
                return 200, {"schema": "owner-memory-loop-v1", "running": False,
                             "enabled": False, "model_invoked": False,
                             "weights_updated": False}
            return 200, {"enabled": True, **self.memory_loop.status()}
        if name == "engine-growth" and method == "GET":
            with self.app._lock:
                return 200, engine_growth_report(self.root)
        if name == "models" and method == "GET":
            with self.app._lock:
                return 200, self._model_catalog()
        if name == "hf-model-inventory" and method == "GET":
            try:
                return 200, fetch_owner_models()
            except CatalogUnavailable:
                return 503, {"error": "Public owner Hugging Face inventory unavailable"}
        if name == "model-inventory" and method == "GET":
            if self.vault is None or self.vault.read_host_only("ollama_cloud") is None:
                return 404, {"error": "Ollama Cloud credential is not configured"}
            try:
                names = fetch_public_models()
            except ModelInventoryUnavailable:
                return 503, {"error": "Public Ollama inventory unavailable; no inference was performed"}
            return 200, {"provider": "ollama_cloud", "models": names,
                         "status": "PUBLIC_MODEL_LIST_ONLY",
                         "credential_reused": True, "account_access_verified": False,
                         "inference_attested": False, "model_invoked": False}
        if name == "self-learn-export" and method == "GET":
            return self._self_learn_export(parsed)
        if name == "chat-job" and method == "GET":
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            if set(query) != {"id"} or len(query["id"]) != 1:
                return 400, {"error": "invalid chat job query"}
            return self.chat_jobs.get(query["id"][0])
        if name == "observations" and method == "GET":
            ready = self.device_memory_enabled and self.app.authority.allowed("device_memory")
            return 200, {"enabled": ready, "configured": self.device_memory_enabled,
                         "reapproval_required": self.device_memory_enabled and not ready,
                         "raw_media_accepted": False,
                         "owner": "SINGLE_OWNER_CONSENT", "source_verified": False}
        if name == "bio" and method == "GET":
            signal_probe_enabled = os.environ.get("BEASTBOX_SIGNAL_MODEL_PROBE_ENABLED", "no") == "yes"
            return 200, {"enabled": self.bio_enabled,
                         "cst_preview_enabled": self.cst_preview_enabled,
                         "cns_model_probe_enabled": os.environ.get("BEASTBOX_CNS_MODEL_PROBE_ENABLED", "no") == "yes",
                         "signal_model_probe_enabled": signal_probe_enabled,
                         "quantum_archive": archive_manifest() if signal_probe_enabled else None,
                         "persist_enabled": self.bio_persist_enabled,
                         "remote_enabled": self.bio_remote_allowed,
                         "owner": "SINGLE_OWNER_PREVIEW",
                         "source_verified": False}
        if name == "connections" and method == "GET":
            if self.vault is None:
                return 200, {"vault":"HOST_KEY_REQUIRED","connections":[],"owner":"SINGLE_OWNER_PREVIEW"}
            return 200, self.vault.list_public()
        if len(body) > MAX_BYTES:
            return 413, {"error": "request too large"}
        data = None
        if method == "POST":
            try:
                data = json.loads(body.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("expected JSON object")
            except (UnicodeDecodeError, ValueError, json.JSONDecodeError):
                return 400, {"error": "invalid JSON"}
            # No arbitrary provider URL or environment-variable name may be
            # supplied by an HTTP chat client. Host configuration only.
            if name == "chat" and (set(data) - {"text", "context_ids"}):
                return 400, {"error": "chat accepts only text and selected context IDs"}
            if name == "context" and (
                set(data) != {"scope", "name", "text"} or data.get("scope") != "temporary_attachment"
            ):
                return 400, {"error": "cloud context is temporary attachment data only"}
        if name == "authority":
            # Cloud owner session exposes ONLY master stop, not host grants.
            if set(data) != {"action"} or data["action"] != "master_stop":
                return 400, {"error": "cloud authority supports only master_stop"}
            with self._stop_lock:
                self._stop_epoch += 1
                return self.app._authority({"action": "master_stop"})
        if name == "activation":
            action = data.get("action")
            if action == "stop" and set(data) == {"action", "reason"}:
                # Stop bypasses the model-held lock. Provider calls already
                # started cannot be preempted by the queue.
                return self.app._activation_request(data)
            if action == "enqueue_maintenance" and set(data) == {"action"}:
                return self.chat_jobs.run_when_idle(
                    lambda: self._guarded_queue_mutation(data, request_stop_epoch))
            if action == "run" and set(data) == {"action", "max_tasks", "wall_seconds"}:
                tasks, seconds = data["max_tasks"], data["wall_seconds"]
                if type(tasks) is not int or type(seconds) not in (int, float) or (
                        not 1 <= tasks <= 3 or not 0.1 <= seconds <= 8):
                    return 400, {"error": "activation run budget exceeded"}
                return self.chat_jobs.run_when_idle(
                    lambda: (403, {"error":"Owner stop invalidated pending run"}) if
                    request_stop_epoch != self._stop_epoch else
                    self.app.dispatch("POST", "/api/activation", data))
            if action in {"resume", "cancel"}:
                return self.chat_jobs.run_when_idle(
                    lambda: self._guarded_queue_mutation(data, request_stop_epoch))
            return 400, {"error": "unsupported owner activation action"}
        if name == "cns-model-probe":
            with self.app._lock:
                return self.chat_jobs.run_when_idle(lambda: cns_model_probe(data))
        if name == "signal-model-probe":
            with self.app._lock:
                return self.chat_jobs.run_when_idle(lambda: signal_model_probe(data))
        if name == "guest-local":
            if isinstance(data, dict) and set(data) & CLIENT_STATE_KEYS:
                return 400, {"error": "Invalid bounded guest request"}
            if not self.chat_jobs.acquire_guest():
                # Spark on receipt (Cory, 2026-11-03): the message arrived; its
                # spark is recorded even though the guest slot is busy, and the
                # 429 carries the receipt so the client can hold and resend.
                body = {"error": "Owner inference or local guest slot is busy",
                        "retry_after_seconds": 5,
                        "waited_seconds": self.chat_jobs.guest_wait_seconds}
                tick = record_guest_spark(self.root, data.get("guest_identity")) \
                    if isinstance(data, dict) else None
                if tick is not None:
                    body["spark"] = {"fired": True, "tick": tick,
                                     "at": int(time.time()), "label": SPARK_LABEL}
                return 429, body
            try:
                from beastbox.reason_codes import timed_guest_call
                return timed_guest_call("guest-local", lambda: guest_local_infer(self.root, data))
            finally:
                self.chat_jobs.release_guest()
        if name == "guest-growing":  # Growing Zeref, not the pin (beastbox/growing.py); same guest slot
            if isinstance(data, dict) and set(data) & CLIENT_STATE_KEYS:
                return 400, {"error": "Invalid bounded guest request"}
            if not self.chat_jobs.acquire_guest():
                return 429, {"error": "Owner inference or local guest slot is busy", "retry_after_seconds": 5}
            try:
                from beastbox.reason_codes import timed_guest_call
                return timed_guest_call("guest-growing", lambda: growing_infer(self.root, data))
            finally:
                self.chat_jobs.release_guest()
        if name == "chat-start":
            return self.chat_jobs.start(data)
        if name == "models":
            with self.app._lock:
                return self.chat_jobs.run_when_idle(
                    lambda: self._model_action(data, stop_epoch=request_stop_epoch))
        if name == "connections":
            with self.app._lock:
                if data.get("action") in {"activate", "remove", "save", "update_model"}:
                    return self.chat_jobs.run_when_idle(
                        lambda: self._connection_action(data, stop_epoch=request_stop_epoch))
                return self._connection_action(data)
        if name == "azure-read":
            with self.app._lock:
                return self.chat_jobs.run_when_idle(lambda: self._azure_read_action(data))
        if name == "bio":
            return self._bio_action(data)
        if name == "features":
            return self._features_action(data)
        if name == "observations":
            return self._observation_action(data)
        if name == "sensorium":
            return self._sensorium_action(data)
        return self.app.dispatch(method, parsed.path, data)


def _features_action_impl(data: dict) -> tuple[int, dict]:
    """Owner device pushes numbers it extracted ON the device (never a recording): RR intervals, light samples,
    Muse band powers, or audio/voice/music/heart feature maps. Stored as features + hashes only."""
    if data.get("opt_in") is not True:
        return 400, {"error": "owner opt-in required"}
    kind = data.get("kind")
    try:
        if set(data) == {"kind", "opt_in", "payload"} and kind in ("heart", "light", "eeg_muse"):
            src = extract_numeric(kind, data["payload"], opt_in=True, site="on-device")
        elif set(data) == {"kind", "opt_in", "features"} and kind in (AUDIO_KINDS | {"heart", "light", "eeg_muse"}):
            feats = data["features"]
            if not isinstance(feats, dict) or not feats or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in feats.values()):
                return 400, {"error": "features must be a map of numbers"}
            src = make_source(kind, feats, site="on-device")
        else:
            return 400, {"error": "send {kind, opt_in, payload} for heart/light/eeg_muse numbers or {kind, opt_in, features}"}
        FeatureStore().put(kind, src)
    except (ValueError, KeyError, TypeError):
        return 400, {"error": "invalid or unrecognized features; raw recordings are not accepted"}
    return 200, {"stored": kind, "feature_sha256": src["provenance"]["feature_sha256"], "raw_retained": False,
                 "extraction_site": "on-device", "fresh_for": "see routing freshness window; keep pushing to stay fresh"}


class Handler(BaseHTTPRequestHandler):
    server_version = "BeastBoxOwnerBridge/1"
    protocol_version = "HTTP/1.1"

    @property
    def bridge(self) -> OwnerBridge:
        return self.server.bridge

    def _emit(self, status: int, value: dict) -> None:
        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            # A disconnected HTTP client must not crash the owner bridge or log sensitive output.
            return

    def _handle(self, method: str) -> None:
        # The only unauthenticated path: bounded, non-sensitive runtime readiness
        # for a managed HTTPS reverse proxy. The pin fingerprint and the recomputed
        # lived-chain and diary-chain receipts (head, entry count, subject id only).
        # No model, owner state, or event payloads are returned.
        if method == "GET" and self.path == "/healthz":
            self._emit(200, served_pin_health(self.bridge.root))
            return
        auth = self.headers.get("Authorization", "")
        if method == "POST":
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._emit(400, {"error": "missing or invalid Content-Length"})
                return
            if not 0 <= length <= MAX_BYTES:
                self._emit(413, {"error": "request too large"})
                return
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                self._emit(415, {"error": "JSON content type required"})
                return
            raw = self.rfile.read(length)
        else:
            raw = b""
        status, result = self.bridge.dispatch(method, self.path, auth, raw)
        self._emit(status, result)

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_OPTIONS(self) -> None:
        self._emit(405, {"error": "CORS disabled"})

    def log_message(self, format: str, *args: object) -> None:
        # Never log user prompts, bearer values, record text, raw paths or credentials.
        return


def served_pin_health(data_dir: Path | None = None) -> dict:
    """Public, non-secret readiness: which public pin this image was built for,
    which checkpoint the private loopback model is serving, and the chain heads
    recomputed from the chains this bridge serves: the lived backbone store and
    the diary chain his life runs on. Step, checkpoint sha, chain heads, entry
    counts, and subject ids are public. No owner state, event payloads, keys,
    or prompts are returned."""
    from beastbox.rawrphos_local import STEP as PIN_STEP, SHA as PIN_SHA, status as native_pin_status
    body = {"ready": True, "service": "beastbox-owner-bridge", "schema": "beastbox-bridge-health-v2",
            "pin_step": PIN_STEP, "pin_checkpoint_sha256": PIN_SHA,
            "served_step": None, "served_checkpoint_sha256": None,
            "served_readiness": "UNKNOWN", "serving_pin": False,
            "lived_chain": public_lived_chain(data_dir),
            "diary_chain": public_diary_chain(data_dir)}
    try:  # additive: which bounded context fields this bridge accepts (lets the site send self-memory only when known)
        from beastbox.guest_hebbian import CONTEXT_CAPS
        body["context_fields"] = sorted(CONTEXT_CAPS)
    except Exception:
        pass
    try:  # capability only: an older bridge reports unavailable and does not call a model to guess the schema
        from beastbox.lived_prompt import capability_receipt
        body["lived_state"] = capability_receipt()
    except Exception:
        body["lived_state"] = {
            "schema": "lived-state-capability-v1",
            "state_conditioning": "unavailable",
            "changes_model_tensors": False,
            "clients_submit_state": False,
        }
    try:
        ready = native_pin_status()
        body["served_readiness"] = str(ready.get("readiness"))
        if ready.get("readiness") == "INSTALLED_AND_READY":
            body["served_step"] = ready.get("loaded_step")
            body["served_checkpoint_sha256"] = ready.get("checkpoint_sha256")
        body["serving_pin"] = (body["served_step"] == PIN_STEP
                               and body["served_checkpoint_sha256"] == PIN_SHA)
    except Exception:  # health must never crash the bridge
        body["served_readiness"] = "STATUS_ERROR"
    return body


class Server(ThreadingHTTPServer):
    daemon_threads = True
    bridge: OwnerBridge


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--port", type=int, default=11521)
    args = parser.parse_args()
    root = args.data_dir.expanduser().absolute()
    if not root.is_dir() or root.is_symlink():
        parser.error("data directory must be a pre-existing real durable directory")
    if str(root).startswith(("/tmp/", "/var/task/", "/run/", "/dev/shm/")):
        parser.error("ephemeral directory refused for production substrate")
    token = os.getenv("BEASTBOX_CLOUD_BRIDGE_TOKEN", "")
    try:
        bridge = OwnerBridge(root, token)
    except ValueError as exc:
        parser.error(str(exc))
    if not 1 <= args.port <= 65535:
        parser.error("port must be in 1..65535")
    server = Server(("127.0.0.1", args.port), Handler)
    server.bridge = bridge
    print(f"BEAST BOX OWNER BRIDGE: loopback: {args.port}; durable root configured; bearer required; no public bind.", flush=True)
    try:
        server.serve_forever()
    finally:
        if bridge.memory_loop is not None:
            bridge.memory_loop.stop()
        server.server_close()


if __name__ == "__main__":
    main()
