# Listing submissions — a kit, not a to-do list

Where the directory is already listed, where it is worth listing, and the exact line to paste.
Everything here was checked against the target repository's own README at the time of writing;
sections move, so re-read the target's header before you open the pull request.

**Disclose authorship.** You are the maintainer of this list, and more than one of these
repositories now asks directly ("Is this your product?"). Say so in the first line — a disclosed
self-submission is normal; a hidden one gets closed.

---

## Submitted

| Repository | Pull request | State |
| --- | --- | --- |
| [neutraltone/awesome-stock-resources](https://github.com/neutraltone/awesome-stock-resources) | [#435 — Add Free for Creators to Aggregated Content](https://github.com/neutraltone/awesome-stock-resources/pull/435) | Open, mergeable, no review comments yet. The body was rewritten on 2026-10-18 to stop quoting a hardcoded entry count — it said "172 assets" while the directory was already larger, which is the exact drift this project generates its own numbers to avoid |
| [bradtraversy/design-resources-for-developers](https://github.com/bradtraversy/design-resources-for-developers) | [#1848 — [Teeny Icons] -> [Icons]](https://github.com/bradtraversy/design-resources-for-developers/pull/1848) | **Closed out 2026-12-08, goal achieved by another route.** The repository now has pull requests disabled (`gh pr view` reports it, the REST pull endpoint returns 404) and the README's Teeny Icons row already points at `https://github.com/smhmd/teenyicons`, so the dead domain is gone. The PR was only ever a URL correction; there is nothing left to chase |
| [agmmnn/awesome-blender](https://github.com/agmmnn/awesome-blender) | [#157 — Add Free for Creators to Texture libraries](https://github.com/agmmnn/awesome-blender/pull/157) | Open, mergeable, one file. Placed after `MatCaps` in `📦 Resources → 🌑 Textures`, beside `3DAssets.one`; the body says outright that no directory section exists and offers to move it, which is cheaper than being told the placement is wrong |
| [heyalexej/awesome-images](https://github.com/heyalexej/awesome-images) | [#90 — Add Free for Creators to the photo resources list](https://github.com/heyalexej/awesome-images/pull/90) | Open, mergeable, one line between `foodiesfeed.com` and `freerangestock.com`. The body argues from their own convention — every entry there already states whether attribution or a free account is required — and offers to close if they want the list kept photo-only |
| [noteflakes/awesome-music](https://github.com/noteflakes/awesome-music) | [#190 — Add Free for Creators to Related lists](https://github.com/noteflakes/awesome-music/pull/190) | Open, mergeable, one line at the end of `Other Awesomeness → Related lists`. The repository has no CI, so nothing to turn green; the body names the scope gap ("a directory, not a library") before the maintainer has to |

### What the Teeny Icons case taught us

The entry was already in that list, and its domain had been taken over — the replacement site answers
`200` with a normal title, so **it is indistinguishable from a live resource to any status-code
checker**, including [`scripts/linkcheck.py`](scripts/linkcheck.py). That blind spot is now recorded in
CONTRIBUTING.md's table of things a status code hides. The project itself survived under a different
home (MIT, `smhmd/teenyicons`), which is also why the fix is a URL correction rather than a removal:
their validator cannot express "this resource is gone", because a correction has to retain the name or
the URL.

The generalisable habits: when a listed domain looks wrong, check whether the *project* moved before
concluding the resource is dead; prefer a repository home over a marketing domain; and do not trust a
green link check for a domain whose content you have never actually read.

## Already listed

| Repository | Where | Note |
| --- | --- | --- |
| [bradtraversy/design-resources-for-developers](https://github.com/bradtraversy/design-resources-for-developers) | `## Others` | Added already. `Others` is that README's catch-all; a move into a topical section would need a maintainer's call, not a PR from here |

## Worth submitting

### 1. neutraltone/awesome-stock-resources → `## Aggregated Content`

Their section definition is "a liberal mixture of content aggregated from other free resources
and made available at one central point" — which is exactly what this is. The neighbouring
entries are `All The Free Stock`, `Libre Stock`, `Stock Up`, `The Stocks`.

Paste at the end of the `## Aggregated Content` list (keep their alphabetical-ish order):

```markdown
* [Free for Creators](https://github.com/skyzhao1223/free-for-creators) - A license-transparent directory of free creator assets: every entry records the license, whether attribution is required, whether it is safe in monetized content, and whether an account is needed. CC0 data.
```

- Repository: <https://github.com/neutraltone/awesome-stock-resources>
- Read their [CONTRIBUTING](https://github.com/neutraltone/awesome-stock-resources/blob/master/CONTRIBUTING.md) first; the list is curated by hand and rejects entries it cannot verify.
- Suggested PR title: `Add Free for Creators to Aggregated Content`

### 2. Kavex/GameDev-Resources → **closed, the repository is archived**

Sections are asset-type based (`2D Assets`, `3D Assets`, `Audio Assets`,
`Multiple Graphic Collections`, `Blogs and Portals`). This directory is a cross-asset index
rather than a single asset pack, so **check the current section list on the day** and pick the
closest index-style slot; if none fits, that is a signal not to submit rather than to force it
into `Blogs and Portals`.

**2026-12-06: do not open this one.** The repository reports `archived: true` and has merged
nothing since 2026-04-10, with 51 pull requests left open — anything submitted now would sit in
that queue unanswered. Its upstream, [ellisonleao/magictools](https://github.com/ellisonleao/magictools),
is still active (merged as recently as 2026-12-04) and has replaced it in our Related Lists,
but its submission rules require entries to be explicitly about game development, which a
cross-media asset directory is not — so it is a sister list to link, not a target to submit to.

- Repository: <https://github.com/Kavex/GameDev-Resources> (archived)

### 3. ripienaar/free-for-dev → probably **not**

They index services that offer a free tier for developers (`## Design and UI`,
`## Storage and Media Processing`). A directory of third-party assets is not a service with a
free tier, so it does not belong in either section. Listed here so the decision is recorded
rather than re-litigated: **skip unless their contributing guide says otherwise.**

## Not applicable

- **public-apis** — the Related Lists entry is about APIs; this is not one. It does expose
  `site/data/all.json`, but that is a dataset, not an API with terms.
- **Sister lists in our own README** — `free-for-dev`, `awesome-stock-resources`,
  `magictools` and `design-resources-for-developers` are already linked from
  [README.md](README.md#related-lists); that link is inbound, not a submission.

## Before opening any of these

1. Re-read the target's `CONTRIBUTING.md` and README header — sections are renamed often.
2. Check the directory is not already there (search the raw README for `free-for-creators`
   and for the repository URL).
3. Use the one-line format the target uses, and match its punctuation: some lists want a
   trailing period, some do not, and several require a licence marker.
4. Disclose that you maintain it, in the first line of the PR body.
5. Do not paste our README's columns in. Their format is `* [Name](url) - sentence.`; the
   licence-transparency argument belongs in the PR body, not inside the list item.

## Reciprocity check on the five Related Lists (2026-12-06)

Each of the five lists linked from [README.md](README.md#related-lists) was re-checked through
the GitHub API for three things: whether it already links back, whether it accepts a new
entry, and whether its maintainer still merges. The answers moved two of them out of "worth a
pull request" entirely, so the numbers are recorded here rather than rediscovered later.

| List | Links back? | Accepts us? | Maintainer merges? | Verdict |
| --- | --- | --- | --- | --- |
| bradtraversy/design-resources-for-developers | Yes, in `## Others` | Already listed | Yes — pushed 2026-11-26, 5 open PRs | The only live reciprocal link of the five |
| neutraltone/awesome-stock-resources | No — PR [#435](https://github.com/neutraltone/awesome-stock-resources/pull/435) still open | Yes, `## Aggregated Content` | No — last merge 2026-02-11, 148 PRs queued, zero review comments | Keep the PR open, stop expecting it |
| Kavex/GameDev-Resources | No | No — repository is **archived** | No — archived 2026-04 after merging #61 | Replaced in Related Lists with its active upstream `magictools` |
| ellisonleao/magictools (replacement) | No | Rule says game-dev-only; we are a cross-media directory | Yes — merged PRs on 2026-12-04 | Link it as a sister list; do not submit |
| ripienaar/free-for-dev | No | No — free SaaS tiers, not asset directories | n/a | Out of scope |
| public-apis/public-apis | No | No — APIs only | n/a | Out of scope |

Two things this check settled:

- **An archived list cannot reciprocate, and we were still pointing readers at one.** The
  Related Lists entry for `GameDev-Resources` was replaced with `magictools`, the list it was
  forked from, which is still merging pull requests. Both READMEs are generated, so the change
  lives in `scripts/build_readme.py`.
- **The dormant case is detectable in advance.** A pull request body is a poor place to
  discover that the target has merged nothing in ten months; checking `pushed_at` and the date
  of the last merged pull request takes one API call and would have set expectations for
  #435 correctly on day one. Add that check to the top of the list for any future target.

## Three replacement targets, screened the same way (2026-12-06)

The five above are exhausted, so the next three were found by looking for lists that already
carry an entry of the same shape as ours — an index or a meta-search across several asset
sites — rather than by looking for lists about assets. A list that already hosts one directory
has a slot for a second; a list that hosts only single sites does not.

| Target | Stars | Last merge | Slot that already exists | Risk |
| --- | --- | --- | --- | --- |
| [agmmnn/awesome-blender](https://github.com/agmmnn/awesome-blender) | 7,867 | 2026-12-03 (three in a week, 7 open) | `## 📦 Resources` → `### 🌑 Textures`, next to `3DAssets.one` — a cross-site search engine | Their guide rejects links "submitted primarily for backlinks"; ours is free and open source, but say so plainly rather than leaning on it |
| [heyalexej/awesome-images](https://github.com/heyalexej/awesome-images) | 2,520 | 2026-06-19 (batch of three: licence corrections, dead-link pruning, link-check CI) | A flat list that already holds `AllTheFreeStock`, an aggregator | Merges arrive in batches roughly every few months — expect to wait, not to be refused |
| [noteflakes/awesome-music](https://github.com/noteflakes/awesome-music) | 2,565 | 2026-05-27 (batch of four, 79 open) | `## Related lists` under `Other Awesomeness` — the section exists to cross-link lists | Their quality bar is written for libraries ("tests", "documented"); a directory is a stretch, but every neighbour in that section is a list |

> Status 2026-12-06: all three submitted —
> [#157](https://github.com/agmmnn/awesome-blender/pull/157),
> [#90](https://github.com/heyalexej/awesome-images/pull/90),
> [#190](https://github.com/noteflakes/awesome-music/pull/190). Each body states the maintainer
> stake in its first line, argues from the target's own convention rather than from our feature
> list, and offers to move or close rather than defend the placement. Two of the three sit in
> batch-merge queues that last emptied in May and June, so silence is the expected reply, not a
> refusal.

Insertion lines, matched to each list's own format:

```markdown
# awesome-blender — last bullet of the "CC0 & Open PBR Texture Libraries" group, after MatCaps
    - [Free for Creators](https://github.com/skyzhao1223/free-for-creators) : Directory of free asset sources that records the licence, attribution requirement and monetization safety of each entry, with a weekly automated link check.

# awesome-images — between foodiesfeed.com and freerangestock.com (alphabetical)
* [Free for Creators](https://github.com/skyzhao1223/free-for-creators) - a licence-transparent index of free photo, footage, music, sound, font and 3D sources; every entry states licence, attribution and whether it is safe in monetised work

# awesome-music — end of "Related lists" (F sorts after the A's)
* [Free for Creators](https://github.com/skyzhao1223/free-for-creators) - A curated, licence-transparent directory of free music, sound-effect, footage, font and 3D asset sources for creators.
```

Rejected on the third test rather than the second, for the record:
[devanshutak25/3d-resources](https://github.com/devanshutak25/3d-resources) merges daily and
has an `asset-source` entry type, but every one of its sixteen subsections is 3D-specific
(models, HDRIs, PBR, rigs) — a cross-media directory would be the only entry there that is not
a 3D resource, which is the "no slot, do not force it" signal from above.
[brabadu/awesome-fonts](https://github.com/brabadu/awesome-fonts) is the most active list found
(merged 2026-12-02) but is font-only; we would be a directory among foundries.

Also screened and dropped for dormancy: `gztchan/awesome-design` (2024-07),
`bayandin/awesome-awesomeness` (last merge 2022-03), `noahbuscher/inspire` (2024-03),
`madjin/awesome-cc0` (2024-09), `chasedooley/mostly-free-resources-for-almost-everyone`
(2024-02), `PullJosh/best-free-things` (2021).
