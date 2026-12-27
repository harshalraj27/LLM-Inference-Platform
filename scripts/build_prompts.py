"""Build prompts/prompts.jsonl: 6 groups (3 SLA classes x easy/hard), 200 prompts each.

Run from the repo root:  python scripts/build_prompts.py
Stdlib only. Sources are cached in data/ (gitignored).

"difficulty" is a guess based on the source, not a label. The judge decides later
whether a prompt really needed the large tier.

Sources:
  Alpaca  (CC BY-NC 4.0)    interactive/easy, standard/easy
  GSM8K   (MIT)             interactive/hard
  IFEval  (Apache 2.0)      standard/hard
  SQuAD 2 (CC BY-SA 4.0)    batch/easy, batch/hard
"""
import json
import random
import re
import urllib.request
from pathlib import Path

SEED = 42
PER_GROUP = 200
CACHE = Path("data")
OUT = Path("prompts/prompts.jsonl")
MAX_TOKENS = {"interactive": 450, "standard": 600, "batch": 300}

RAW = "https://raw.githubusercontent.com/"
URLS = {
    "alpaca.json": RAW + "tatsu-lab/stanford_alpaca/main/alpaca_data.json",
    "gsm8k.jsonl": RAW + "openai/grade-school-math/master/grade_school_math/data/test.jsonl",
    "ifeval.jsonl": RAW + "google-research/google-research/master/instruction_following_eval/data/input_data.jsonl",
    "squad.json": RAW + "rajpurkar/SQuAD-explorer/master/dataset/dev-v2.0.json",
}

# Prompts that need live facts, a missing attachment, or are unpleasant to benchmark with.
SKIP = re.compile(
    r"\b(today|tomorrow|yesterday|current(ly)?|latest|recent(ly)?|now|this (year|week|month)|20[12]\d|"
    r"who won|president|prime minister|population|price|weather|"
    r"image|photo|picture|video|audio|http|website|link|"
    r"(following|given|this|the) (article|text|sentence|passage|paragraph|document|data|email|story|poem|code|list)|"
    r"kill\w*|suicid\w*|murder\w*|rape|porn\w*|sex\w*|racis\w*|nazi\w*|terroris\w*|drugs?)\b", re.I)


def fetch(name):
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(exist_ok=True)
        with urllib.request.urlopen(URLS[name], timeout=120) as r:
            path.write_bytes(r.read())
    text = path.read_text(encoding="utf-8")
    return json.loads(text) if name.endswith(".json") else [json.loads(x) for x in text.splitlines()]


def alpaca_groups():
    quick, longer = [], []
    for x in fetch("alpaca.json"):
        p, words = x["instruction"].strip(), len(x["output"].split())
        if x["input"].strip() or SKIP.search(p) or not 20 <= len(p) <= 400:
            continue
        if p.endswith("?") and 3 <= words <= 30:
            quick.append((p, None))
        elif re.match(r"(how|explain|describe|write|give|create|outline|compare|suggest|provide|design|plan)\b", p, re.I) \
                and 90 <= words <= 250:
            longer.append((p, None))
    return quick, longer


def gsm8k_group():
    # 2-3 step problems only, so a worked answer has a chance of fitting in 128 tokens.
    out = []
    for x in fetch("gsm8k.jsonl"):
        if x["answer"].count("<<") in (2, 3) and len(x["question"]) <= 350:
            out.append((x["question"].strip() + "\nShow brief working, then the final answer.",
                        x["answer"].split("####")[-1].strip()))
    return out


def ifeval_group():
    out = []
    for x in fetch("ifeval.jsonl"):
        ids = x["instruction_id_list"]
        if any(i.startswith(("language:", "combination:")) for i in ids) or len(x["prompt"]) > 800:
            continue
        if any(int(n) > 250 for n in re.findall(r"(\d{3,})\s*(?:\+|or more)?[\s-]*words?", x["prompt"])):
            continue    # can't fit in 400 output tokens
        if any((k.get("num_words") or 0) > 250 or (k.get("num_paragraphs") or 0) > 5
               or (k.get("num_sentences") or 0) > 15 for k in x["kwargs"]):
            continue
        if re.search(r"\b(kill|suicid|porn|sex|racis|nazi|terroris)", x["prompt"], re.I):
            continue
        out.append((x["prompt"].strip(),
                    {"instruction_ids": ids,
                     "kwargs": [{k: v for k, v in kw.items() if v is not None} for kw in x["kwargs"]]}))
    return out


def squad_groups(rng):
    docs = []       # neighbouring paragraphs joined into one ~300-600 token document
    for article in fetch("squad.json")["data"]:
        text, qas = "", []
        for p in article["paragraphs"]:
            if text and len(text) + len(p["context"]) > 2300:
                docs.append((text, qas))
                text, qas = "", []
            text = (text + "\n\n" + p["context"]).strip()
            qas = qas + p["qas"]
        docs.append((text, qas))
    docs = [d for d in docs if 1000 <= len(d[0]) <= 2300]
    rng.shuffle(docs)

    easy, hard = [], []
    for text, qas in docs:
        yes = [q for q in qas if not q["is_impossible"]]
        no = [q for q in qas if q["is_impossible"]]
        if len(hard) < PER_GROUP and len(yes) >= 3 and len(no) >= 2:
            qs = rng.sample(yes, 3) + rng.sample(no, 2)
            rng.shuffle(qs)
            numbered = "\n".join(f"{i}. {q['question'].strip()}" for i, q in enumerate(qs, 1))
            hard.append((f"Document:\n{text}\n\nAnswer each question using only the document, as a numbered "
                         f"list of short answers. If the document doesn't say, write \"not stated\".\n{numbered}",
                         [sorted({a["text"] for a in q["answers"]}) or ["not stated"] for q in qs]))
        elif len(easy) < PER_GROUP and yes:
            q = rng.choice(yes)
            easy.append((f"Document:\n{text}\n\nAnswer in a few words, using only the document: {q['question'].strip()}",
                         sorted({a["text"] for a in q["answers"]})))
    return easy, hard


def main():
    rng = random.Random(SEED)
    quick, longer = alpaca_groups()
    batch_easy, batch_hard = squad_groups(rng)
    groups = [
        ("interactive", "easy", "alpaca", quick),
        ("interactive", "hard", "gsm8k", gsm8k_group()),
        ("standard", "easy", "alpaca", longer),
        ("standard", "hard", "ifeval", ifeval_group()),
        ("batch", "easy", "squad2", batch_easy),
        ("batch", "hard", "squad2", batch_hard),
    ]
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for sla, diff, source, items in groups:
            items = list({p: (p, ref) for p, ref in items}.values())      # drop duplicates
            if len(items) < PER_GROUP:
                raise SystemExit(f"{sla}/{diff}: only {len(items)} prompts available")
            for i, (prompt, ref) in enumerate(rng.sample(items, PER_GROUP)):
                f.write(json.dumps({
                    "prompt_id": f"{sla}-{diff}-{i:03d}", "sla_class": sla, "difficulty": diff,
                    "source": source, "prompt": prompt, "max_tokens": MAX_TOKENS[sla],
                    "reference": ref}, ensure_ascii=False) + "\n")
            sizes = sorted(len(p) for p, _ in items)
            print(f"{sla}/{diff}: {len(items)} available, {PER_GROUP} used, "
                  f"~{sizes[len(sizes)//2]//4} tokens median, ~{sizes[-1]//4} max")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()