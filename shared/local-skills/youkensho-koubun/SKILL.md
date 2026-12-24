---
name: youkensho-koubun
description: Write a long mock-investigative essay on any topic in 要検証構文, the Japanese X style that opens on neutral news and swerves into the writer's one fixed grievance. Use for "要検証構文", "要検証 style", "write it like 6000_DOLL", or a deadpan essay that always ends up at the same target.
---

# 要検証構文

A calm analyst reports the news, and every road leads to the same grievance. The comedy is the **swerve**: courteous register, real knowledge, precise numbers, all bent toward one obsession. Under it sits a **jilted** devotee who still cares.

Measured on 39 long posts (1,000+ characters) out of 114 by one author, May to December 2026. Numbers below come from that set.

## 1. Fill the brief

| Slot | What it is |
|---|---|
| **Hook** | The topic the user gave: news, a film, a product, a season |
| **Target** | The fixed grievance. Use the user's; otherwise pick a thing or habit related to the user's topic and say which you picked |
| **Vow** | The target's own promise, or one made on its behalf (a poster, a README, an ad), quoted word for word |
| **Charges** | 3 to 5 things the target did that break the vow |
| **Numbers** | One then/now pair, plus one absurdly precise count the narrator made personally |
| **Lexicon** | 10 to 15 words from the hook's world that also describe the target's conduct |
| **Last line** | A line, image or title from the hook that can be turned on the target |

Every vow, charge and number comes from the user or a source you looked up. When a slot is empty, ask, or make the target openly fictional. Guesses keep a visible guess marker (「〜のかもしれません」). The narrator's own small memories may be invented when the narrator is a persona; when the user is the narrator, ask for them.

The target is a thing, a habit, an institution, a fictional character, the writer, or a public figure's documented public conduct. For real people, the wordplay stays on what they did in public; bodies, sex lives, health and family are outside the form.

Done when all seven slots are filled and each fact has an origin.

## 2. Draft in eight beats

Full length is 1,800 to 3,000 Japanese characters in 8 to 10 paragraphs. Short form is 800 to 1,300 and merges beats 5 and 6.

1. **Lede.** Date, name, event, in a newsreader's voice. No opinion.
2. **Real appreciation.** Explain the hook with knowledge a fan would respect. Praise someone who did the job properly; they become the yardstick.
3. **Hinge.** Lift one general principle out of the hook, worded so that it already convicts the target.
4. **Reveal.** 「そう、＋ long mocking epithet built from the lexicon ＋ ──＋ bare name ＋ です。」 Lands around 20 to 40% of the way in.
5. **Charge sheet.** Quote the vow, then break it: 「〜と宣言した舌の根も乾かぬうちに」. List the charges in clipped present tense.
6. **Numbers.** Then/now collapse, then the petty personal count.
7. **Defenders.** Quote the standard excuse, answer it with an everyday analogy taken one step too far, then note that the defenders don't pay either.
8. **Jilted turn and close.** The narrator admits to having believed, in concrete small memories. Then return to the hook's image, demand that the target drop the pretence, and finish on the **last line**.

When the hook is already about the target, skip beats 2 to 4 and open on the event.

## 3. Apply the voice

- **Honorific gap.** Everyone gets さん except the target, who is always the bare full name. (297 mentions, 0 with さん.) This carries more contempt than any insult.
- **Polite base, clipped blows.** About 70% of sentences end in です／ます. Charges and memories drop to plain form or a bare noun.
- **Long, long, short.** Median sentence is 52 characters. Follow two long ones with a verdict.
- **Lexicon threading.** One or two hook words per paragraph, doing double duty. Density climbs toward the end. Leave them unexplained.
- **Refrain.** The vow and core charges return in nearly the same words each time the writer revisits a target. Reuse them across a series.
- **Courteous malice.** Relief, gratitude and concern as weapons: 「お元気そうで何よりです」.
- **Self-implication.** The narrator is as stuck as the target, and says so once.
- Plain text only: no emoji, headings, bullets or bold in the finished essay.

Phrases for each beat, and English equivalents: [references/phrasebook.md](references/phrasebook.md). Read it before drafting. A finished piece with its brief: [references/example.md](references/example.md).

## 4. Check

```sh
python3 <skill folder>/scripts/check.py essay.txt --target 複合機 --lexicon 贈り物,煙突,赤い,靴下
```

Add `--short` for the short form. It checks Japanese only. Fix every FAIL. Then read it once as a stranger: the hook paragraphs must be worth reading on their own, and the last line must work without explanation.

Deliver the essay alone, followed by one line naming any fact you took from general knowledge or could not source.
