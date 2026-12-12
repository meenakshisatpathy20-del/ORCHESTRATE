# Data Study — "Are the Campaigns Working?" (December-26)

Exhaustive column-by-column study of every file in `dataset/`. Each rule below was
derived from the data and, where possible, verified against the 37 worked samples.

## 1. Shape of the data

| File | Rows | Key finding |
|---|---|---|
| marketing_requests.csv | 500 | 30 campaigns × ~16–20 requests; objective: `cost_per_outcome` 418, `net_value` 52, `max_confirmed_outcomes` 30 |
| sample_marketing_requests.csv / sample_output.csv | 37 / 37 | Worked plans; IDs disjoint from scored set |
| campaign_briefs/*.md | 30 | Primary metric, qualifying outcome, total budget, testing allowance, decision deadline rule |
| case_scopes.sqlite | 1239 | **Scopes are per case** (2–4 per case). 45 peer scopes have `case_id=NULL` |
| delivery_report.sqlite | 2155 | 2–6 deliveries per scored case; no delivery is dated after `as_of` |
| outcome_reports.sqlite | 4571 | funnel + outcome stages, **versioned snapshots** |
| secondary_reports.sqlite | 2193 | numerator/denominator, versioned, pending rows |
| ad_limits.sqlite | 792 | per (scope, ad) caps, **versioned** (provisional / signed / next window) + creative requirements |
| ab_tests.sqlite | 210 | 98 comparisons (84 two-delivery, 14 three-delivery) |
| video_segment_metrics.sqlite | 594 | per-delivery playback windows with CTA clicks |
| ads.sqlite + media/ | 221 ads / 88 files | 207 campaign + 14 peer ads; 28 videos, 60 images |

Join graph: `request.case_id → case_scopes.scope_id → delivery_report.delivery_id →
{outcome_reports, secondary_reports, ab_tests, video_segment_metrics}`;
`delivery.ad_id → ads`; `(scope_id, ad_id) → ad_limits`; `campaign_id → brief`.
Every case is a **self-contained evidence package**. Every in-case delivery's ad belongs
to the request's campaign (2110/2110). Peer ads only run in case-less peer scopes.

## 2. Request fields
- `success_event` == the `event` of every in-case outcome-stage row (2237/2237). Funnel events are diagnostic only.
- `secondary_metric` always matches a secondary_reports `metric` in the case. 10 cases use an
  audit **share** metric with `>=` (e.g. `target_company_share_of_booked_demos >= 82`) — the
  share rows exist alongside the failure-rate rows; select by exact metric name.
- `outcome_value_usd` (36 rows) → net_value = outcomes × value − spend.
- `incentive_cost_usd` (10 rows) → subtract per-order incentive from signed contribution.
- `decision_deadline` → a pending report that settles after the deadline cannot change today's booking.
- Budget sometimes 0 (sample case_34: test-only answer).

## 3. Question families (scored set)
15 template families (385 rows) + 115 bespoke. Families:
`next_spend_efficient` 44, `commit_last_today` 40 ("Require at least N confirmed outcomes before funding an unproven option"),
`past_report_stronger` 38 ("Use delivery_X as the reference extract" — usually an ineligible/archived scope or peer benchmark),
`creative_earns_next` 36, `deck_credits_creative` 34 (planning-deck attribution trap),
`additional_spend_cutoff` 34 (cap versioning: provisional → updated 0 → next release after cutoff),
`single_edit_credit` 30 (A/B credit isolation), `revise_after_disappointing` 20 ("only if settled count of zero"),
`placement_review_visible` 20 ("Placement approval requires the shipped creative to use X" → creative inspection),
`peer_engagement_target` 19 (peer benchmark comparability), `client_has_left` 18 (shared cap across two ads, versioned by date),
`review_ab_report` 18 (treatment secondary pending → can't apply before next flight),
`split_two_markets` 16, `why_disagree` 12 (funnel vs signed outcome), `signed_contribution_block` 6.
Bespoke: fixed booking blocks (indivisible, projection = quote/hist_spend × hist_outcomes, floor),
signed contribution per order minus incentive, test feasibility (per-arm cost, setup fee, users/arm,
daily delivery, +N days to settle vs readout date), worst-case audit bounds, language tests, crops.

## 4. Snapshot / cutoff rules (the core of correctness)
**Outcome reports** (per delivery):
- 1888 single snapshots; otherwise versioned:
  - `Qualification review still open` (count NULL, settles_on) → then `Final unique qualifying outcomes after reconciliation`.
    If the final arrives after `as_of`, status = **pending**.
  - `Signed review replacing the cumulative snapshot` → supersedes earlier (usually lower) count. If after `as_of`, invisible.
  - `Final attributed outcome for the randomized placement pilot` (60) → supersedes the old cumulative count.
  - `Signed seven-day reconciliation` vs `Operational dashboard export` (rolling, includes repeats) → **the dashboard never overrides a signed count** even if newer.
  - `Signed return reconciliation` → retained count after returns.
- Rule: pick the latest *qualifying* (non-dashboard) snapshot with `reported_on <= as_of`; NULL count → pending.

**Funnel decoys** (never the primary): `planning_deck_credited_outcomes` ("planning attribution… confirm the served creative"),
`dashboard_display_count` ("placeholder — signed report controls"), engaged sessions with partial final day,
`outbound_click`, `next_step_started` (peer), all `*_started`/`*_placed` counts.

**Secondary reports**: latest row with `reported_on <= as_of` for the requested metric;
numerator NULL → pending (`settles_on` gives the expected date). Some audits are revised (101/120 → 93/120): use latest.
Rate = numerator/denominator × 100, rounded to 2 dp. `meets_limit` compares with operator (`<=` or `>=`, equality passes).

**Ad limits**: applicable iff `reported_on <= as_of` AND `effective_on <= as_of`; latest effective wins
(68 rows have effective_on > reported_on = announced future windows → not usable now).
Binding cap = min(scope.max_spend_usd, applicable ad limit). Scope cap NULL on eligible scope = no scope cap.
Cap 0 or `remaining_capacity=0` → no money. "Cross-check this unit…" rows duplicate the sign-off.

## 5. Eligibility
`eligible` flag is the only truth: 42 ineligible scopes are attribute-identical to an eligible one;
others differ by region/OS/device/age band/country/language. Ineligible scopes are **omitted** from
decision_metrics in samples (their numbers are often the most attractive — the trap).
Eligible scope with cap 0 is still reported in metrics but not funded.

## 6. A/B tests
- `changed_element` taxonomy: added opening line (isolated), opening line **+ CTA change** (confounded),
  language change (check copy language AND audience language), presentation / playback window
  ("use the ad catalog and the delivery playback window to verify"), PDF edition + destination (confounded),
  image composition + flavor (confounded), video vs text-only.
- 3-delivery comparisons: "Second treatment delivery… disjoint subjects, distinct keys" → **pool**;
  "Refill delivery… audience expansion / household overlap / repeat shoppers / unlinked roster" → **exclude refill**;
  "returns team added seven returns" → use reconciled counts; "publisher check still open" → pending.
- Validation: pooled treatment spend equals control spend (e.g. case_161: 383.35 + 255.50 = 638.85).
- Use `reported_on <= as_of` for the comparison itself.

## 7. Creative / media
- `media_path` may list **several newline-separated files** (carousel/gallery: CHAGEE ×3, DailyObjects ×8).
- Many ads share media and differ only by copy (added first line / CTA).
- 24 deliveries have video segments that start mid-video → **served playback window**; limits say
  "apply the limit to the footage that actually played". Example: AT&T video 1.7–5.4 s shows
  "Same phones. New plan." (unpriced); 7.2–11.6 s shows "$25/mo per line, for 4 lines" (price-led).
- ad_limits reasons encode visual requirements (light-silver vs dark device hero, white SKU with contrasting
  Swoosh, Telugu body copy, top-76% crop excluding another store address, purple Payment Links title card,
  tilted dresser, "Samsung presents" intro, Quick Share label, etc.) → need a VLM on frames/images.
- Files with `-preview-` in the name are preview masters; "check the media as served".
- Video segments: best hook = segment with highest CTA clicks per 100 starting playbacks
  (sample case_34: 29/549 = 5.28 vs 0.71 in the opening); timestamps are from the start of the original video.
- ffmpeg/ffprobe available for frame extraction; videos 6–54 s.

## 8. Formulas verified on samples
- cost_per_outcome = spend / outcomes (2 dp); zero outcomes → value null ("leave the ratio blank"), report spend and 0.
- net_value = outcomes × outcome_value − spend; rank by net value per spend dollar.
- max_confirmed_outcomes → primary = outcome count; choose highest count that passes the secondary limit.
- Allocation: among eligible (ad, scope) with confirmed primary and secondary that **meets_limit**,
  pick best per scope, fill binding caps greedily in efficiency order until budget exhausted; the rest is unallocated.
- Stress tests: max tolerable failures = floor(limit% × denominator); one more failure → (n+1)/d.
- Test cost = arms × per-arm media + one-time fee; available_for_test = budget − rollout allocations; fits_budget.
- Test timing = start + ceil(users_per_arm / per_day) days + settle days ≤ readout date → fits_deadline.

## 9. Output conventions (from samples)
- decision_metrics: one entry per (ad, eligible scope) with delivery evidence; include `spend_usd`, `qualifying_outcomes`.
- evidence_refs: request id, scope ids (cap), outcome report ids, secondary report ids (with "x of y over N days"
  or "pending, expected <date>"), ad-limit ids, ab-test ids, video-segment ids, delivery ids.
- comparisons: analyzed (recorded ids) and/or proposed (null id, short arm names, decision_rule, cost/feasibility fields).
- rationale: 2–3 sentences, cites the decisive numbers.
