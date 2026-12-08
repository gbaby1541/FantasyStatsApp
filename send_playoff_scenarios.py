"""Playoff scenarios email.

Rules:
- 6 teams make the playoffs; seeds 1-2 get a first-round bye.
- Seeds 1-5 by record. Tiebreakers:
    * 2 teams tied: head-to-head; if even (e.g. 1-1) or never played -> total points.
    * 3+ teams tied: head-to-head among the group ONLY if every pair played the
      same number of games; otherwise total points.
- Seed 6 = team with the most total points among teams not in seeds 1-5.

Because future points are unknown, any tiebreak that falls to points is treated
as "could go either way" when determining what is clinched.
"""
import os
import sys
import itertools

# Default to Gary only unless --league is passed
if "--league" not in sys.argv:
    os.environ["TEST_EMAIL"] = os.environ.get("PLAYOFF_EMAIL_TO", "garybalkus@gmail.com")

import send_weekly_recap as swr  # noqa: E402

PLAYOFF_TEAMS = 6
RECORD_SEEDS = 5
BYES = 2


def winner_of(g):
    w = g.get("winner")
    hs = g.get("home", {}).get("totalPoints", 0) or 0
    as_ = g.get("away", {}).get("totalPoints", 0) or 0
    if w == "HOME" or (w not in ("AWAY", "TIE") and hs > as_):
        return "HOME"
    if w == "AWAY" or (w not in ("HOME", "TIE") and as_ > hs):
        return "AWAY"
    return "TIE"


def load_league(raw, week):
    members = {m["id"]: swr.normalize_owner_name(f"{m.get('firstName', '')} {m.get('lastName', '')}")
               for m in raw.get("members", [])}
    names = {}
    for t in raw.get("teams", []):
        oid = t.get("owners", [None])[0] if t.get("owners") else None
        owner = members.get(oid, "Unknown")
        names[t["id"]] = owner.split()[0] if owner != "Unknown" else t.get("name", "Unknown")

    wins = {tid: 0.0 for tid in names}
    pf = {tid: 0.0 for tid in names}
    h2h_w = {}   # (a,b) -> wins of a over b
    h2h_g = {}   # frozenset -> games played
    remaining = []
    for g in raw.get("schedule", []):
        if g.get("playoffTierType", "NONE") != "NONE":
            continue
        h, a = g.get("home", {}), g.get("away", {})
        if not h or not a:
            continue
        hid, aid = h.get("teamId"), a.get("teamId")
        wk = g.get("matchupPeriodId", 0)
        if wk > week:
            remaining.append((wk, hid, aid))
            continue
        pf[hid] += h.get("totalPoints", 0) or 0
        pf[aid] += a.get("totalPoints", 0) or 0
        res = winner_of(g)
        key = frozenset((hid, aid))
        h2h_g[key] = h2h_g.get(key, 0) + 1
        if res == "HOME":
            wins[hid] += 1
            h2h_w[(hid, aid)] = h2h_w.get((hid, aid), 0) + 1
        elif res == "AWAY":
            wins[aid] += 1
            h2h_w[(aid, hid)] = h2h_w.get((aid, hid), 0) + 1
        else:
            wins[hid] += 0.5
            wins[aid] += 0.5
            h2h_w[(hid, aid)] = h2h_w.get((hid, aid), 0) + 0.5
            h2h_w[(aid, hid)] = h2h_w.get((aid, hid), 0) + 0.5
    losses = {tid: (week_games(raw, tid, week)) - wins[tid] for tid in names}
    return names, wins, losses, pf, h2h_w, h2h_g, sorted(remaining)


def week_games(raw, tid, week):
    n = 0
    for g in raw.get("schedule", []):
        if g.get("playoffTierType", "NONE") != "NONE" or g.get("matchupPeriodId", 0) > week:
            continue
        if tid in (g.get("home", {}).get("teamId"), g.get("away", {}).get("teamId")):
            n += 1
    return n


def group_compare(group, h2h_w, h2h_g):
    """Return dict team -> h2h score within group, or None if points decide."""
    if len(group) == 2:
        a, b = group
        wa, wb = h2h_w.get((a, b), 0), h2h_w.get((b, a), 0)
        if wa == wb:
            return None
        return {a: wa, b: wb}
    counts = {h2h_g.get(frozenset(p), 0) for p in itertools.combinations(group, 2)}
    if len(counts) != 1 or 0 in counts:
        return None
    return {t: sum(h2h_w.get((t, o), 0) for o in group if o != t) for t in group}


def rank_bounds(tid, wins, h2h_w, h2h_g):
    """Best/worst possible record-seed for tid when future points are unknown."""
    more = sum(1 for o in wins if o != tid and wins[o] > wins[tid])
    tied = [o for o in wins if o != tid and wins[o] == wins[tid]]
    if not tied:
        return more + 1, more + 1
    scores = group_compare([tid] + tied, h2h_w, h2h_g)
    if scores is None:
        return more + 1, more + 1 + len(tied)
    sure_ahead = sum(1 for o in tied if scores[o] > scores[tid])
    unsure = sum(1 for o in tied if scores[o] == scores[tid])
    return more + 1 + sure_ahead, more + 1 + sure_ahead + unsure


def current_seeds(wins, pf, h2h_w, h2h_g):
    """Actual seeding today using real points for points-based tiebreaks."""
    order = []
    for w in sorted({*wins.values()}, reverse=True):
        group = [t for t in wins if wins[t] == w]
        scores = group_compare(group, h2h_w, h2h_g) if len(group) > 1 else None
        if scores:
            group.sort(key=lambda t: (scores[t], pf[t]), reverse=True)
        else:
            group.sort(key=lambda t: pf[t], reverse=True)
        order.extend(group)
    top5 = order[:RECORD_SEEDS]
    outside = order[RECORD_SEEDS:]
    sixth = max(outside, key=lambda t: pf[t])
    rest = [t for t in outside if t != sixth]
    return top5 + [sixth] + rest  # index 5 = 6th seed (points); 7-12 in standings order


def analyze(names, wins, pf, h2h_w, h2h_g, remaining):
    teams = list(names)
    res = {t: {"best": 99, "worst": 0, "by_wins": {}} for t in teams}
    outcomes = []
    for outcome in itertools.product((0, 1), repeat=len(remaining)):
        w = dict(wins)
        hw = dict(h2h_w)
        hg = dict(h2h_g)
        own = {t: 0 for t in teams}
        for (wk, h, a), o in zip(remaining, outcome):
            win, lose = (h, a) if o == 0 else (a, h)
            w[win] += 1
            own[win] += 1
            hw[(win, lose)] = hw.get((win, lose), 0) + 1
            k = frozenset((h, a))
            hg[k] = hg.get(k, 0) + 1
        br = {}
        wr = {}
        for t in teams:
            best, worst = rank_bounds(t, w, hw, hg)
            br[t] = best
            wr[t] = worst
            r = res[t]
            r["best"] = min(r["best"], best)
            r["worst"] = max(r["worst"], worst)
            bw = r["by_wins"].setdefault(own[t], {"best": 99, "worst": 0})
            bw["best"] = min(bw["best"], best)
            bw["worst"] = max(bw["worst"], worst)
        outcomes.append((own, br, wr))
    return res, outcomes


def fmt_record(w, l):
    s = f"{int(w)}-{int(l)}"
    if w != int(w):
        s = f"{w:g}-{l:g}"
    return s


def join_or(items):
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} OR {items[1]}"
    return ", ".join(items[:-1]) + f", OR {items[-1]}"


def a_an(word):
    return "an" if word and word[0].lower() in "aeiou" else "a"


def join_and(items):
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + f" &amp; {items[-1]}"


def find_clinch_clauses(t, target, names, outcomes, games_left):
    """Return human-readable list of minimal clinch paths (self wins and/or rival losses)."""
    if all(wr[t] <= target for _, _, wr in outcomes):
        return []
    self_k = None
    for k in range(1, games_left + 1):
        sub = [wr[t] <= target for ow, _, wr in outcomes if ow[t] >= k]
        if sub and all(sub):
            self_k = k
            break

    clauses = []
    if self_k is not None:
        clauses.append(f"{self_k} win{'s' if self_k != 1 else ''}")

    others = [o for o in names if o != t]
    max_k = (self_k - 1) if self_k is not None else games_left
    for k in range(max_k, -1, -1):
        # Evaluate strictly at ow[t] == k so conditions already implied by >= self_k are excluded
        sub_out = [(ow, wr[t] <= target) for ow, _, wr in outcomes if ow[t] == k]
        if not sub_out or all(ok for _, ok in sub_out):
            continue
        failing = [ow for ow, ok in sub_out if not ok]

        found = []
        # 1) Single rival losing m games
        single_1 = set()
        for r in others:
            for m in range(1, games_left + 1):
                matched = [ok for ow, ok in sub_out if (games_left - ow[r]) >= m]
                if matched and all(matched):
                    lbl = f"{a_an(names[r])} {names[r]} loss" if m == 1 else f"{m} {names[r]} losses"
                    found.append(lbl)
                    if m == 1:
                        single_1.add(r)
                    break

        # 2) Pairs, triples, or quads of rivals each losing at least 1 game
        cand_rivals = [r for r in others if r not in single_1 and any(ow[r] == games_left for ow in failing)]
        for size in (2, 3, 4):
            hits = []
            for comb in itertools.combinations(cand_rivals, size):
                matched = [ok for ow, ok in sub_out if all((games_left - ow[r]) >= 1 for r in comb)]
                if matched and all(matched):
                    hits.append(f"losses by {join_and([names[r] for r in comb])}")
            if hits:
                found.extend(hits)
                if size >= 3:
                    break
            elif found:
                break

        prefix = f"{k} win{'s' if k != 1 else ''} + " if k > 0 else ""
        for lbl in found[:3]:
            clauses.append(prefix + lbl)

    return clauses


def find_tiebreak_clauses(t, target, names, outcomes, games_left, wins):
    """Return minimal help needed (while winning out) to stay alive for top `target` via tiebreak."""
    sub_out = [(ow, br[t] <= target) for ow, br, _ in outcomes if ow[t] == games_left]
    if not sub_out or not any(ok for _, ok in sub_out):
        return []
    if all(ok for _, ok in sub_out):
        return ["SELF"]

    # Prefer referencing direct contenders (within games_left wins of t) over already-clinched/eliminated teams
    others = sorted(
        [o for o in names if o != t],
        key=lambda o: (0 if wins[t] <= wins[o] <= wins[t] + games_left else 1, -wins[o]),
    )
    clauses = []
    covered_masks = set()
    single_1 = set()
    # 1) Single rival losing m games
    for r in others:
        for m in range(1, games_left + 1):
            idxs = frozenset(i for i, (ow, _) in enumerate(sub_out) if (games_left - ow[r]) >= m)
            if idxs and all(sub_out[i][1] for i in idxs):
                if idxs not in covered_masks:
                    covered_masks.add(idxs)
                    lbl = f"{a_an(names[r])} {names[r]} loss" if m == 1 else f"{m} {names[r]} losses"
                    clauses.append(lbl)
                if m == 1:
                    single_1.add(r)
                break

    # 2) Single rival losing + another rival winning (e.g. to force a 3-way points tiebreak)
    base_rate = sum(ok for _, ok in sub_out) / len(sub_out)
    for r in others:
        if r in single_1:
            continue
        r_idxs = [i for i, (ow, _) in enumerate(sub_out) if (games_left - ow[r]) >= 1]
        if not r_idxs or not any(sub_out[i][1] for i in r_idxs) or all(sub_out[i][1] for i in r_idxs):
            continue
        if (sum(sub_out[i][1] for i in r_idxs) / len(r_idxs)) <= base_rate:
            continue
        win_helpers = []
        for h in others:
            if h == r or h in single_1:
                continue
            h_alone = [ok for ow, ok in sub_out if ow[h] >= 1]
            if h_alone and all(h_alone):
                continue
            idxs = frozenset(i for i in r_idxs if sub_out[i][0][h] >= 1)
            if idxs and all(sub_out[i][1] for i in idxs) and idxs not in covered_masks:
                covered_masks.add(idxs)
                win_helpers.append(names[h])
        if win_helpers:
            h_str = " or ".join(win_helpers)
            clauses.append(f"{a_an(names[r])} {names[r]} loss + {a_an(win_helpers[0])} {h_str} win")

    # 3) If still nothing, check pairs/triples of rival losses
    if not clauses:
        failing = [ow for ow, ok in sub_out if not ok]
        cand_rivals = [r for r in others if r not in single_1 and any(ow[r] == games_left for ow in failing)]
        for size in (2, 3):
            for comb in itertools.combinations(cand_rivals, size):
                matched = [ok for ow, ok in sub_out if all((games_left - ow[r]) >= 1 for r in comb)]
                if matched and all(matched):
                    clauses.append(f"losses by {join_and([names[r] for r in comb])}")
            if clauses:
                break

    return clauses[:4]


def scenario_lines(t, r, games_left, names, outcomes, wins):
    lines = []
    if r["worst"] <= BYES:
        lines.append("Has clinched a first-round bye.")
        if r["worst"] == 1:
            lines.append("Has clinched the #1 overall seed.")
        else:
            clauses = find_clinch_clauses(t, 1, names, outcomes, games_left)
            if clauses:
                lines.append(f"Clinches the #1 overall seed with {join_or(clauses)}.")
        return "BYE", lines
    if r["worst"] <= RECORD_SEEDS:
        status = "CLINCHED"
        lines.append("Has clinched a playoff spot.")
        if r["best"] <= BYES:
            clauses = find_clinch_clauses(t, BYES, names, outcomes, games_left)
            if clauses:
                lines.append(f"Clinches a bye with {join_or(clauses)}.")
            else:
                lines.append("Can still earn a bye, but needs help (tiebreakers/points).")
        else:
            lines.append("Cannot finish top 2 &mdash; no bye possible.")
        return status, lines
    if r["best"] > RECORD_SEEDS:
        return "POINTS", ["Can no longer finish top 5 by record. Only path is the 6th seed (points)."]
    status = "ALIVE"
    clauses = find_clinch_clauses(t, RECORD_SEEDS, names, outcomes, games_left)
    win_lbl = "a win" if games_left == 1 else f"winning out ({games_left}-0)"
    if clauses:
        lines.append(f"Clinches a top-5 spot outright with {join_or(clauses)}.")
    # Show tiebreak-based paths if winning out alone does not clinch outright
    bw_all = r["by_wins"].get(games_left)
    if bw_all and bw_all["best"] <= RECORD_SEEDS and bw_all["worst"] > RECORD_SEEDS:
        tb_clauses = find_tiebreak_clauses(t, RECORD_SEEDS, names, outcomes, games_left, wins)
        if tb_clauses == ["SELF"]:
            lines.append(f"With {win_lbl}, they are guaranteed at least a points tiebreak for a top-5 spot.")
        elif tb_clauses:
            joined = join_or([f"{win_lbl} + {c}" for c in tb_clauses])
            prefix = "Also stays" if clauses else "Stays"
            lines.append(f"{prefix} alive for top 5 (via points tiebreak) with {joined}.")
        elif not clauses:
            lines.append(f"Winning out ({games_left}-0) keeps them alive, but they need help or a points tiebreak.")
    for k in range(games_left - 1, -1, -1):
        bw = r["by_wins"].get(k)
        if bw and bw["best"] > RECORD_SEEDS:
            lines.append(f"With {k} win{'s' if k != 1 else ''}, they fall out of the top 5 and need the points spot.")
            break
    if r["best"] <= BYES:
        lines.append("A first-round bye is still mathematically possible.")
    return status, lines


BADGE = {
    "BYE": ("#2ea043", "CLINCHED BYE"),
    "CLINCHED": ("#3b82f6", "CLINCHED PLAYOFFS"),
    "ALIVE": ("#d6a75c", "IN THE HUNT"),
    "POINTS": ("#c5221f", "POINTS ONLY"),
}


def build_html(stats, week, games_left, names, wins, losses, pf, seeds, res, remaining, outcomes):
    sixth = seeds[RECORD_SEEDS]
    sixth_pf = pf[sixth]
    seed_of = {t: i + 1 for i, t in enumerate(seeds)}

    sched_by_team = {t: [] for t in names}
    for wk, h, a in remaining:
        sched_by_team[h].append(f"Wk {wk} vs. {names[a]}")
        sched_by_team[a].append(f"Wk {wk} vs. {names[h]}")

    rows = ""
    for t in seeds:
        s = seed_of[t]
        status, lines = scenario_lines(t, res[t], games_left, names, outcomes, wins)
        if s == PLAYOFF_TEAMS:
            outside_after_6 = seeds[PLAYOFF_TEAMS:]
            runner = max(outside_after_6, key=lambda x: pf[x]) if outside_after_6 else None
            if runner is not None:
                lines.append(f"Holds the points-based 6th seed, <strong>{pf[t] - pf[runner]:.2f}</strong> pts ahead of {names[runner]}.")
        elif s > PLAYOFF_TEAMS:
            span = "in the final week" if games_left == 1 else f"over the final {games_left} weeks"
            if status == "POINTS":
                lines.append(f"Needs to outscore <strong>{names[sixth]}</strong> by <strong>{sixth_pf - pf[t]:.2f}</strong>+ pts {span} to pass them for the 6th seed.")
            else:
                lines.append(f"Needs to outscore <strong>{names[sixth]}</strong> by <strong>{sixth_pf - pf[t]:.2f}</strong>+ pts {span} to steal the 6th seed (if still outside the top 5).")
        elif status not in ("BYE", "CLINCHED"):
            lines.append(f"Fallback: {pf[t] - sixth_pf:+.2f} pts vs. current 6th seed ({names[sixth]}) if they drop out of the top 5.")
        color, label = BADGE[status]
        seed_tag = f"#{s}" + (" &bull; BYE" if s <= BYES else (" &bull; PTS" if s == PLAYOFF_TEAMS else ""))
        rem_str = ", ".join(sched_by_team.get(t, []))
        rem_html = f'<div style="font-size:11px;color:#3d5045;margin-top:4px;">Remaining: {rem_str}</div>' if rem_str else ""
        divider = ""
        if s == BYES + 1 or s == PLAYOFF_TEAMS + 1:
            txt = "BYE LINE" if s == BYES + 1 else "PLAYOFF LINE"
            divider = f'<div style="text-align:center;color:#725624;font-size:10px;font-weight:800;letter-spacing:2px;margin:6px 0 10px;border-top:2px dashed #9c7836;padding-top:6px;">{txt}</div>'
        rows += f"""
        {divider}
        <div style="background-color:#badccb;border-radius:12px;padding:14px 16px;margin-bottom:10px;">
          <table style="width:100%;border-collapse:collapse;"><tr>
            <td style="font-family:Georgia,serif;font-size:17px;font-weight:800;color:#0f1f18;">
              <span style="color:#725624;">{seed_tag}</span>&nbsp; {names[t]}
              <span style="font-family:-apple-system,Arial,sans-serif;font-size:12px;color:#3d5045;font-weight:600;">&nbsp;{fmt_record(wins[t], losses[t])} &bull; {pf[t]:.2f} PF</span>
            </td>
            <td style="text-align:right;"><span style="background:{color};color:#fff;font-size:10px;font-weight:800;letter-spacing:1px;padding:4px 8px;border-radius:6px;white-space:nowrap;">{label}</span></td>
          </tr></table>
          {rem_html}
          <ul style="margin:8px 0 0;padding-left:18px;color:#1a2e24;font-size:13px;line-height:1.55;">
            {''.join(f'<li>{l}</li>' for l in lines)}
          </ul>
        </div>"""

    pr_leader = swr.build_power_rankings_leader_card(stats)
    pr_table = swr.build_power_rankings_table_card(stats)
    heading = "Final Week Playoff Scenarios" if games_left == 1 else "Playoff Scenarios"
    page_title = "Final week playoff scenarios" if games_left == 1 else "Playoff scenarios"

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{page_title}</title></head>
<body style="background-color:#1e1f24;margin:0;padding:25px 12px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
  <div style="max-width:600px;margin:0 auto;">
    <div style="text-align:center;margin-bottom:24px;padding:10px 0;">
      <div style="color:#d6a75c;font-size:11px;font-weight:800;letter-spacing:3px;text-transform:uppercase;margin-bottom:8px;">LEAGUE DISPATCH &bull; AFTER WEEK {week} &bull; {games_left} WEEK{'S' if games_left != 1 else ''} LEFT</div>
      <h1 style="color:#ffffff;font-size:26px;font-weight:800;margin:0 0 16px 0;">{heading}</h1>
      <a href="https://gbaby1541.github.io/FantasyStatsApp/" style="display:inline-block;padding:11px 22px;background-color:#2ea043;color:#ffffff;text-decoration:none;font-weight:700;border-radius:8px;font-size:13px;">Open Fantasy Companion App &rarr;</a>
    </div>

    <div style="color:#d6a75c;font-size:13px;font-weight:800;letter-spacing:2px;text-transform:uppercase;margin:28px 0 12px 4px;">THE PLAYOFF PICTURE</div>
    <div style="background-color:#cde8da;border-left:5px solid #9c7836;border-radius:12px;padding:18px 18px;margin-bottom:22px;">
      <p style="color:#1a2e24;font-size:12px;line-height:1.5;margin:0 0 14px;">
        6 teams make it. Seeds 1&ndash;2 get a bye. Seeds 1&ndash;5 go by record (tiebreak: head-to-head, then total points).
        Seed 6 goes to the highest-scoring team outside the top 5. Since future points are unknown, nobody is truly eliminated &mdash; teams on the outside are shown how far they trail the 6th seed.
      </p>
      {rows}
    </div>

    {pr_leader}
    {pr_table}
  </div>
</body></html>"""


def main():
    raw = swr.get_espn_data()
    stats = swr.process_data(raw)
    week = stats["week"]
    names, wins, losses, pf, h2h_w, h2h_g, remaining = load_league(raw, week)
    weeks_left = sorted({r[0] for r in remaining})
    games_left = len(weeks_left)
    print(f"Completed through week {week}; remaining regular-season weeks: {weeks_left} ({len(remaining)} games)")
    seeds = current_seeds(wins, pf, h2h_w, h2h_g)
    res, outcomes = analyze(names, wins, pf, h2h_w, h2h_g, remaining)
    for i, t in enumerate(seeds):
        status, lines = scenario_lines(t, res[t], games_left, names, outcomes, wins)
        print(f"{i+1:>2}. {names[t]:<10} {fmt_record(wins[t], losses[t]):<6} {pf[t]:8.2f}  best={res[t]['best']} worst={res[t]['worst']} {status} | {' / '.join(lines)}")
    html = build_html(stats, week, games_left, names, wins, losses, pf, seeds, res, remaining, outcomes)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "playoff_scenarios_preview.html")
    with open(out, "w") as f:
        f.write(html)
    print(f"Preview written to {out}")
    if "--send" in sys.argv:
        subject = "Final week playoff scenarios" if games_left == 1 else "Playoff scenarios"
        swr.send_email(subject, html)


if __name__ == "__main__":
    main()
