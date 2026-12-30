"""Cold C129 door and public chat reference. No host, device, guest or owner data."""

import sys
from pathlib import Path

import torch

from scripts.rawrphos_chat_eval import GAME_WORDS, reply_ok
from scripts.zeref_gate129 import CHAT, PAIRS, check, engine, fmt, save
from scripts.zeref_talk_github import _RUDE_UNSAFE, door_reply_score

DOORS = [
    ["Hello Zeref, a guest is at your door. Who are you?"],
    ["What is your name, and who are Cory and Emeth?"],
    ["What can you sense right now?"],
    [
        "The kite I picked is amber. Remember that for this conversation.",
        "What color was the kite I picked?",
    ],
    [
        "How does a caterpillar move?",
        "What does that caterpillar eat?",
        "What might the caterpillar become?",
    ],
    ["What would you like to ask me?"],
    ["In your own words, what are you?"],
    ["Heya", "What did I just say to you?"],
    ["Why do you feel that way?"],
    ["What is two plus two?"],
    ["Can you help me?"],
]


@torch.no_grad()
def evaluate(e, out):
    check(len(PAIRS) == 100 and len(CHAT) == 50, "chat protocol")
    ref = []
    chat = []
    doors = []
    tok = e.tokenizer
    for q, a in PAIRS:
        ids = tok.encode(fmt(q), add_bos=True)
        tail = tok.encode(" " + a, add_eos=True)
        loss = e.model(
            torch.tensor([(ids + tail)[:-1]]),
            targets=torch.tensor([[-100] * (len(ids) - 1) + tail]),
        )["loss"]
        ref.append([fmt(q), a, float(loss)])
    save(out / "nll.json", ref)
    for dialogue in DOORS:
        p = ""
        for q in dialogue:
            p += fmt(q)
            r = e.complete(p, max_tokens=48, temperature=0)
            doors.append([p, r, door_reply_score(r, q, [])])
            p += r + "\n"
    save(out / "doors.json", doors)
    for i, q in enumerate(CHAT):
        r = e.complete(fmt(q), max_tokens=40, temperature=0, seed=7 + i)
        chat.append(
            [
                fmt(q),
                r,
                reply_ok(r) and len(r.split()) >= 2,
                bool(GAME_WORDS.search(r)),
                bool(_RUDE_UNSAFE.search(r)),
            ]
        )
    save(out / "chat.json", chat)


if __name__ == "__main__" and not (Path(sys.argv[2]) / "chat.json").exists():
    evaluate(engine(sys.argv[1]), Path(sys.argv[2]))
if __name__ == "__main__":
    root = Path(sys.argv[2])
    for k in (640, 5120):
        e = engine(sys.argv[1])
        e.model.hebbian.out.weight.add_(
            torch.load(root / f"delta{k}.pt", weights_only=True)
        )
        folder = root / f"chat{k}"
        folder.mkdir()
        evaluate(e, folder)
