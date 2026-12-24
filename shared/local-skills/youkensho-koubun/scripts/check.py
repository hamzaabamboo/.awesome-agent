import argparse
import re
import statistics
import sys

POLITE = re.compile(r"(です|ます|ません|でした|ました|でしょう|ましょう|ください)(か|ね|よ|よね)?[。？]?$")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
MARKUP = re.compile(r"^\s*(#|[-*・] )|\*\*", re.M)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("essay")
    parser.add_argument("--target", required=True)
    parser.add_argument("--lexicon", required=True)
    parser.add_argument("--short", action="store_true")
    args = parser.parse_args()

    with open(args.essay, encoding="utf-8") as handle:
        text = handle.read().strip()
    paragraphs = [p for p in re.split(r"\n+", text) if p.strip()]
    sentences = [s.strip() for s in re.split(r"(?<=[。？])", text) if s.strip()]
    words = [w.strip() for w in args.lexicon.split(",") if w.strip()]
    first = text.find(args.target)
    position = first / len(text) if first >= 0 else None
    polite = sum(bool(POLITE.search(s)) for s in sentences) / len(sentences)
    threaded = sum(any(w in p for w in words) for p in paragraphs)

    low, high, rhythm = (800, 1300, 25) if args.short else (1800, 3600, 38)
    median = statistics.median(len(s) for s in sentences)

    checks = [
        (f"length {low}-{high}", low <= len(text) <= high, len(text)),
        (f"median sentence >= {rhythm}", median >= rhythm, median),
        ("paragraphs 6-14", 6 <= len(paragraphs) <= 14, len(paragraphs)),
        ("target appears by 55%", position is not None and position <= 0.55, position and round(position, 2)),
        ("target never takes さん", f"{args.target}さん" not in text, text.count(f"{args.target}さん")),
        ("someone else takes さん", "さん" in text.replace(f"{args.target}さん", ""), text.count("さん")),
        ("polite endings 50-90%", 0.5 <= polite <= 0.9, round(polite, 2)),
        ("then/now numbers", len(re.findall(r"[0-9０-９]+", text)) >= 3, len(re.findall(r"[0-9０-９]+", text))),
        ("rhetorical question", bool(re.search(r"か[。？]", text)), len(re.findall(r"か[。？]", text))),
        ("quoted vow", "「" in text, text.count("「")),
        ("narrator appears", bool(re.search("私|我々", text)), len(re.findall("私|我々", text))),
        ("lexicon in 60% of paragraphs", threaded / len(paragraphs) >= 0.6, f"{threaded}/{len(paragraphs)}"),
        ("lexicon in last paragraph", any(w in paragraphs[-1] for w in words), [w for w in words if w in paragraphs[-1]]),
        ("plain text", not EMOJI.search(text) and not MARKUP.search(text), ""),
    ]
    for name, passed, value in checks:
        print("PASS" if passed else "FAIL", name, value)
    sys.exit(not all(passed for _, passed, _ in checks))


if __name__ == "__main__":
    main()
