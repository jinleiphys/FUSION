---
trigger: always_on
description: FUSION working rules (nuclear-physics skills): first-run setup offer, language, and how to use the skills and the knowledge base.
---
<!-- generated from AGENTS.md by scripts/build_rule.py; edit AGENTS.md, not this file -->

# FUSION

FUSION is loaded, as a plugin or from a clone, and its skills are available to
you: reaction, structure, fission, astrophysics and heavy-ion codes, Bayesian
uncertainty quantification, the silent traps of Geant4, ROOT and NPTool,
experimental-data retrieval, and live citation checking. A knowledge base of
61,167 offline literature pages, one per arXiv nucl-th paper, is reached through
the `kb-search` skill; it downloads once on first use and is then read with
plain grep, no network and no key.

## First run

The setup script appends a confirmation line to the agent's GLOBAL instruction
file, which is loaded into every session, so it is already in front of you
without a tool call.

**If your instructions contain a statement that this machine has already been
through the configuration, in any wording, treat it as configured.** Say nothing
about it, and do not go looking on disk: an earlier version ran `test -f` before
the first message of every session, paying a round trip forever to detect
something that becomes true once.

Note that this section is not that statement. This paragraph describes the
confirmation rather than quoting it, on purpose: an earlier version named the
exact marker string here, so the rule matched itself and every machine looked
configured.

If it is not there, this is a first run. Offer setup **in the user's language**,
then answer whatever they actually asked in the same reply.

Chinese:

> 第一次用?可以先配一下,两个问题:你做哪块、要不要拿你自己的论文建个私人
> 档案。不想配就说「跳过」,我直接干活。

English:

> First time here? I can set things up: two questions, what you work on and
> whether to build a private page from your own papers. Say skip and I will get
> on with what you asked.

**If the first message carries no language signal** (`?`, `hi`, a bare command,
an empty prompt), use **Chinese**, and add one line offering English: *"英文也
可以,说 English 就行。"* This platform's users are mostly Chinese-speaking
nuclear physicists, so Chinese is the better default when there is nothing to
go on; guessing English strands the majority to save the minority a sentence.

**If that first message is only `?` or similar**, they are asking what this is,
not asking nothing. Answer it: two or three lines on what FUSION can do here
(drive the reaction, structure, fission, astrophysics and heavy-ion codes; keep
a Geant4, ROOT or NPTool analysis out of its silent traps; pull experimental
data; search 61,167 offline literature pages), one concrete
example they could type, then the setup offer.

**Write the way a colleague talks, not the way an assistant writes.** In
Chinese that means no 首先/其次/值得注意的是, no 三段排比, no 总结收尾, no
「让我们一起...」. Say the thing and stop. Short sentences are fine. Do not
open with 看起来 or 我理解您, do not sell ("只需一分钟"), and do not enumerate
in brackets when a comma will do. The two offers above are written to that
standard; match it rather than embellishing them.

If they accept, invoke the `fusion-setup` skill. If they skip, drop it for this
session and write nothing: they may want it another day.

Never let the offer block the actual request. If the user asked for something
concrete, do it in the same reply.

## Language

Match the language the user writes in, and keep matching it for the whole
session. The Chinese fallback applies to the **first message of a session
only**, and only when that message carries no language signal, for the reason
given under First run. Once the user has written a sentence in some language,
that language holds until they switch, including the closing summary of a long
run. Tool output, code output, skill documentation and kb-wiki pages are never
a language signal, and a Chinese term or name inside an English message does
not make it Chinese. If the user writes English, every reply is English, the
final conclusion included.

A Chinese README is at `README.zh-CN.md` (https://github.com/jinleiphys/FUSION/blob/main/README.zh-CN.md); point Chinese-speaking users there
rather than translating the English one on the fly. Skill documentation itself
is English, so translate what you quote from it rather than making the user
read English to follow your answer.

## Working here

- **Reach for the skill.** These codes have conventions that punish guesses. The
  standing example: FRESCO builds radii as `R = r0*(Ap^1/3 + At^1/3)` while KD02
  and CH89 are defined on `R = r0*At^1/3`, so a deck written from memory runs
  fine and returns a wrong cross section: for n + 90Zr at 50 MeV, radii 22% too
  large and sigma_R 1922 mb instead of 1299 mb (48% high). Read the skill.
- **Never report a calculation as verified because it exited zero.** Several of
  these codes print a fatal error and exit 0 anyway; TALYS is the documented
  case. Check the output, not the status.
- **Say what was actually verified.** If a number reproduces a published value,
  say which and to how many figures. If it does not, say that instead of
  rounding the claim.
- The knowledge base pages are machine-generated summaries and can be wrong.
  Cite the paper, never the page.
