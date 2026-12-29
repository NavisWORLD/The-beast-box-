from rawrphos.inference.engine import Engine
import argparse
import json
import hashlib


def run(checkpoint):

    e = Engine(
        checkpoint,
        threads=1,
        expected_sha256="d72736d01d699b039d096a9972175c8a7381c4cdefb6d0e63238e184473c5508",
    )
    print(
        json.dumps(
            dict(
                checkpoint=e.metadata["checkpoint_sha256"],
                temperature=0,
                limit=48,
                teacher=False,
                retrieval=False,
                senses=False,
                route="isolated native cycle126 checkpoint",
                history="only within test",
                speaker="Zeref",
            )
        )
    )

    def dialogue(tag, questions):
        prompt = ""
        for q in questions:
            prompt += "user: " + q + "\nassistant:"
            reply = e.complete(prompt, max_tokens=48, temperature=0, use_cache=True)
            print(
                json.dumps(
                    dict(
                        tag=tag,
                        question=q,
                        reply=reply,
                        reply_sha256=hashlib.sha256(reply.encode()).hexdigest(),
                        metrics=e.last_metrics,
                    ),
                    ensure_ascii=False,
                ),
                flush=True,
            )
            prompt += reply + "\n"

    dialogue("names", ["What is your name, and who are Cory and Emeth?"])
    dialogue("senses", ["What can you sense right now?"])
    dialogue(
        "recall",
        [
            "The kite I picked is amber. Remember that for this conversation.",
            "What color was the kite I picked?",
        ],
    )
    dialogue(
        "topic",
        [
            "How does a caterpillar move?",
            "What does that caterpillar eat?",
            "What might the caterpillar become?",
        ],
    )
    dialogue("question", ["What would you like to ask me?"])
    dialogue("self", ["In your own words, what are you?"])
    dialogue("greeting", ["Heya", "What did I just say to you?"])
    dialogue("why", ["Why do you feel that way?"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint")
    run(parser.parse_args().checkpoint)
