from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .dyn12 import update_dyn12
from .hashutil import sha256_obj

PHI = (1.0 + math.sqrt(5.0)) / 2.0


@dataclass
class CNS:
    """Seven-role software controller.

    Names mirror the documented COSMOS CNS roles: quantum, dark_matter, emeth,
    plasticity, awareness, daemons, surgeon. They are software metaphors, not
    claims of biological equivalence.
    """

    quantum: dict[str, Any] = field(default_factory=dict)
    dark_matter: dict[str, float] = field(default_factory=lambda: {"x": 1.0, "y": 1.0, "z": 1.0})
    emeth: dict[str, Any] = field(default_factory=dict)
    plasticity: dict[str, float] = field(default_factory=lambda: {"trust": 0.5})
    awareness: dict[str, Any] = field(default_factory=dict)
    daemons: list[str] = field(default_factory=list)
    surgeon: dict[str, Any] = field(default_factory=lambda: {"healthy": True, "faults": []})
    step: int = 0

    def _lorenz(self, dt: float = 0.01) -> None:
        sigma, rho, beta = 10.0, 28.0, 8.0 / 3.0
        x, y, z = self.dark_matter["x"], self.dark_matter["y"], self.dark_matter["z"]
        dx = sigma * (y - x)
        dy = x * (rho - z) - y
        dz = x * y - beta * z
        self.dark_matter.update(x=x + dt * dx, y=y + dt * dy, z=z + dt * dz)

    @staticmethod
    def _conditioning_drive(packet: dict[str, Any]) -> list[float] | None:
        raw = packet.get("conditioning_vector")
        if raw is None:
            return None
        if (
            not isinstance(raw, list)
            or len(raw) != 12
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or abs(float(value)) > 1.0
                for value in raw
            )
        ):
            raise ValueError("conditioning_vector must contain 12 finite values in [-1,1]")
        return [float(value) for value in raw]

    def bind_execution(self, mission_state, roles, *, workers, evidence_refs):
        """Bind existing executed worker/maintenance receipts to the seven-role CNS.

        Called only by the runtime after its real stages settle. No worker is
        spawned here, no provider is invoked, no raw evidence is exported, and
        no change is made to dyn12, PHOS, trust, or the Hebbian update rule.
        """
        allowed_status = {"completed", "failed", "not_due", "unavailable", "no_update"}
        clean = []
        for worker in workers:
            name, kind, status = worker["name"], worker["kind"], worker["status"]
            if (not isinstance(name, str) or not name or len(name) > 80
                    or kind not in {"inline_stage", "heartbeat_task"}
                    or status not in allowed_status):
                raise ValueError("invalid CNS worker receipt")
            clean.append({**worker})
        if len(clean) > 16 or len({w["name"] for w in clean}) != len(clean):
            raise ValueError("CNS worker registry invalid or oversized")
        refs = list(evidence_refs)
        if len(refs) > 16:
            raise ValueError("too many current CNS evidence references")
        self.daemons = [w["name"] for w in clean]
        self.emeth = {**self.emeth, "evidence_count": len(mission_state.evidence),
                      "current_reference_count": len(refs),
                      "current_reference_sha256": sha256_obj(refs) if refs else None,
                      "source": "actual selected evidence references, hash only"}
        self.awareness = {**self.awareness,
                          "execution": {"label": "DERIVED", "step": self.step,
                                        "state_sha256": mission_state.digest(),
                                        "dyn12_l2": math.sqrt(sum(float(v)**2 for v in mission_state.dyn12)),
                                        "worker_count": len(clean),
                                        "workers": clean,
                                        "independent_processes_claimed": False}}
        self.surgeon = {**self.surgeon,
                        "maintenance_status": "FAILED" if any(w["status"] == "failed" for w in clean)
                        else "RECORDED" if clean else "UNWIRED"}
        roles.update(emeth=self.emeth, awareness=self.awareness,
                     daemons=list(self.daemons), surgeon=self.surgeon)
        return roles

    def tick(self, mission_state, bridge_packet: dict[str, Any] | None = None) -> dict[str, Any]:
        self.step += 1
        packet = bridge_packet or {}
        self._lorenz()

        spark = [float(x) for x in packet.get("quantum_spark", [])]
        audio = [float(x) for x in packet.get("audio_features", [])]
        conditioning = self._conditioning_drive(packet)
        # Typed fusion is already normalized/projected by source-specific
        # adapters. Prefer it verbatim over the historical spark+audio
        # concatenation so incompatible channel units are not silently mixed.
        drive = conditioning if conditioning is not None else spark + audio
        drive_class = "conditioning" if conditioning is not None else "packet-features"
        if not drive:
            # CONTROL, not a measurement: deterministic Lorenz attractor fallback.
            drive_class = "control-lorenz"
            drive = [self.dark_matter["x"] / 30.0, self.dark_matter["y"] / 30.0, self.dark_matter["z"] / 30.0]
        mission_state.dyn12 = update_dyn12(mission_state.dyn12, drive, step=self.step)

        # PHOS reference scalar: a bounded phi-scaffold readout, not the private PHOS model.
        mission_state.phos = sum(math.cos(PHI * x) for x in mission_state.dyn12) / 12.0

        self.quantum = {
            "spark_present": bool(spark),
            "spark_dim": len(spark),
            "provenance": packet.get("quantum_provenance", {}),
            # Honest drive accounting (2026-12-19 verification): when a
            # conditioning_vector is present it is the dyn12 drive and
            # the quantum spark is recorded, not applied. Claiming the
            # spark fed dyn12 in that path would be false. Without
            # conditioning, spark plus audio is the drive.
            "drive_applied": bool(spark) and conditioning is None,
            "drive_class": drive_class,
        }
        self.emeth = {
            "capsule_hash_present": bool(mission_state.provenance.get("capsule_hash")),
            "evidence_count": len(mission_state.evidence),
        }
        self.plasticity["trust"] = min(1.0, max(0.0, self.plasticity.get("trust", 0.5) + 0.01 * (1 if mission_state.evidence else -1)))
        self.awareness = {
            "mission_id": mission_state.mission_id,
            "current_step": mission_state.current_step,
            "pending": len(mission_state.pending_steps),
        }
        if conditioning is not None:
            self.awareness["conditioning"] = {
                "schema": "generic-model-control-C1..C12",
                "sha256": sha256_obj(conditioning),
                "provenance": packet.get("conditioning_provenance", {}),
            }
        # Surgeon checks what it can actually see this tick instead of
        # reporting healthy unconditionally: dyn12 shape, finiteness,
        # and the unit bound the drive contract promises.
        faults = []
        if len(mission_state.dyn12) != 12:
            faults.append("dyn12_length")
        if any(not math.isfinite(float(v)) for v in mission_state.dyn12):
            faults.append("dyn12_nonfinite")
        elif any(abs(float(v)) > 1.0 for v in mission_state.dyn12):
            faults.append("dyn12_out_of_unit_bound")
        self.surgeon = {
            "healthy": not faults,
            "faults": faults,
            "checked": ["dyn12_length", "dyn12_finite", "dyn12_unit_bound"],
        }
        return {
            "quantum": self.quantum,
            "dark_matter": dict(self.dark_matter),
            "emeth": self.emeth,
            "plasticity": dict(self.plasticity),
            "awareness": self.awareness,
            "daemons": list(self.daemons),
            "surgeon": self.surgeon,
            "dyn12": list(mission_state.dyn12),
            "phos": mission_state.phos,
            "drive_class": drive_class,
        }
