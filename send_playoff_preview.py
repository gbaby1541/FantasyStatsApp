"""End-of-regular-season Week 14 recap & Playoff Preview email.

Includes:
- Final Week (Week 14) Scoreboard
- Playoff Bracket & First-Round Byes (#1 Gary, #2 Blair) + 6th-seed points drama
  (Dave grabbing #6 over Al's 7-7 record, and Mike missing by exact points)
- Week 15 Playoff Matchup Previews with 2026 H2H and All-Time H2H records
- All-Time Records Watch (records tied, broken, or nearly reached in 2026)
- League Payouts
"""
import os
import sys
import json

# Default to Gary only unless --league is passed
if "--league" not in sys.argv:
    os.environ["TEST_EMAIL"] = os.environ.get("PLAYOFF_EMAIL_TO", "garybalkus@gmail.com")

import send_weekly_recap as swr  # noqa: E402
import send_playoff_scenarios as sps  # noqa: E402

DISPLAY_NICKNAMES = {
    "David": "Dave",
    "Michael": "Mike",
}


def disp(first_name):
    return DISPLAY_NICKNAMES.get(first_name, first_name)


def load_history(raw26):
    with open("data.js", "r") as f:
        content = f.read()
    start = content.find("{")
    end = content.find("};\n\nconst currentSeasonOptimal")
    if end == -1:
        end = content.find("};")
    history = json.loads(content[start:end + 1])
    history["2026"] = raw26
    return history


def compute_history_and_records(history):
    """Compute all-time H2H, 2026 H2H, and all-time league records through 2026 Week 14."""
    def first_name(raw_name):
        n = swr.normalize_owner_name(raw_name)
        return n.split()[0] if n and n != "Unknown" else "Unknown"

    weekly_scores = []
    margins = []
    season_wins = []
    season_points = []
    h2h_all = {}
    h2h_2026 = {}

    for year in sorted(history.keys()):
        ydata = history[year]
        if not ydata:
            continue
        members = {
            m["id"]: first_name(f"{m.get('firstName', '')} {m.get('lastName', '')}")
            for m in ydata.get("members", [])
        }
        teams = {}
        for t in ydata.get("teams", []):
            oid = t.get("owners", [None])[0] if t.get("owners") else None
            teams[t["id"]] = members.get(oid, "Unknown")

        w_cnt = {tid: 0 for tid in teams}
        pf_sum = {tid: 0.0 for tid in teams}
        for g in ydata.get("schedule", []):
            h, a = g.get("home"), g.get("away")
            if not h or not a:
                continue
            hs = h.get("totalPoints") or 0.0
            as_ = a.get("totalPoints") or 0.0
            if hs == 0 and as_ == 0:
                continue
            hid, aid = h.get("teamId"), a.get("teamId")
            hn, an = teams.get(hid, "Unknown"), teams.get(aid, "Unknown")
            wk = g.get("matchupPeriodId", 0)
            is_po = g.get("playoffTierType", "NONE") != "NONE"
            if str(year) == "2026" and wk > 14:
                continue

            weekly_scores.append((hs, hn, str(year), wk, an, is_po))
            weekly_scores.append((as_, an, str(year), wk, hn, is_po))
            if hs != as_:
                w_n, l_n, w_s, l_s = (hn, an, hs, as_) if hs > as_ else (an, hn, as_, hs)
                margins.append((w_s - l_s, w_n, l_n, w_s, l_s, str(year), wk, is_po))

            if not is_po:
                pf_sum[hid] += hs
                pf_sum[aid] += as_
                if hs > as_:
                    w_cnt[hid] += 1
                elif as_ > hs:
                    w_cnt[aid] += 1

            pair = tuple(sorted([hn, an]))
            rec = h2h_all.setdefault(pair, {pair[0]: 0, pair[1]: 0, "ties": 0, "po": {pair[0]: 0, pair[1]: 0}})
            if hs > as_:
                rec[hn] += 1
                if is_po:
                    rec["po"][hn] += 1
            elif as_ > hs:
                rec[an] += 1
                if is_po:
                    rec["po"][an] += 1
            else:
                rec["ties"] += 1

            if str(year) == "2026" and not is_po:
                h2h_2026.setdefault(pair, []).append((wk, hn, hs, an, as_))

        for tid, nm in teams.items():
            if pf_sum[tid] > 0:
                season_wins.append((w_cnt[tid], nm, str(year), pf_sum[tid]))
                season_points.append((pf_sum[tid], nm, str(year), w_cnt[tid]))

    return {
        "weekly_scores": sorted(weekly_scores, reverse=True),
        "margins": sorted(margins, reverse=True),
        "closest_margins": sorted(margins),
        "season_wins": sorted(season_wins, key=lambda r: (r[0], r[3]), reverse=True),
        "season_points": sorted(season_points, reverse=True),
        "h2h_all": h2h_all,
        "h2h_2026": h2h_2026,
    }


def fmt_h2h_summary(a, b, h2h_all, h2h_2026):
    pair = tuple(sorted([a, b]))
    rec = h2h_all.get(pair, {a: 0, b: 0, "ties": 0, "po": {a: 0, b: 0}})
    wa, wb, ties = rec.get(a, 0), rec.get(b, 0), rec.get("ties", 0)
    po_a, po_b = rec.get("po", {}).get(a, 0), rec.get("po", {}).get(b, 0)

    if wa > wb:
        all_time = f"<strong>{disp(a)}</strong> leads <strong>{wa}&ndash;{wb}</strong>" + (f"&ndash;{ties}" if ties else "")
    elif wb > wa:
        all_time = f"<strong>{disp(b)}</strong> leads <strong>{wb}&ndash;{wa}</strong>" + (f"&ndash;{ties}" if ties else "")
    else:
        all_time = f"Tied <strong>{wa}&ndash;{wb}</strong>" + (f"&ndash;{ties}" if ties else "")

    if po_a + po_b == 0:
        all_time += " (first-ever playoff meeting)"
    else:
        if po_a > po_b:
            all_time += f" ({disp(a)} leads {po_a}&ndash;{po_b} in playoffs)"
        elif po_b > po_a:
            all_time += f" ({disp(b)} leads {po_b}&ndash;{po_a} in playoffs)"
        else:
            all_time += f" (tied {po_a}&ndash;{po_b} in playoffs)"

    games_26 = h2h_2026.get(pair, [])
    if not games_26:
        this_yr = "Did not play in 2026."
    else:
        parts = []
        for wk, hn, hs, an, as_ in sorted(games_26):
            if hs >= as_:
                parts.append(f"Wk {wk}: <strong>{disp(hn)}</strong> def. {disp(an)} ({hs:.2f}&ndash;{as_:.2f})")
            else:
                parts.append(f"Wk {wk}: <strong>{disp(an)}</strong> def. {disp(hn)} ({as_:.2f}&ndash;{hs:.2f})")
        this_yr = "; ".join(parts)
    return this_yr, all_time


def build_email_html(raw, names, wins, losses, pf, seeds, rec_data):
    # 1. Week 14 Final Scores
    wk14_games = []
    for g in raw.get("schedule", []):
        if g.get("matchupPeriodId") == 14 and g.get("playoffTierType", "NONE") == "NONE":
            h, a = g.get("home", {}), g.get("away", {})
            hn, an = names.get(h.get("teamId"), "Unknown"), names.get(a.get("teamId"), "Unknown")
            hs, as_ = h.get("totalPoints", 0.0) or 0.0, a.get("totalPoints", 0.0) or 0.0
            if hs >= as_:
                wk14_games.append((hn, hs, an, as_))
            else:
                wk14_games.append((an, as_, hn, hs))
    wk14_games.sort(key=lambda x: x[1], reverse=True)

    scoreboard_rows = ""
    for wn, ws, ln, ls in wk14_games:
        scoreboard_rows += f"""
        <tr>
          <td style="padding: 10px 0; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-size: 15px; color: #1a2e24; line-height: 1.5;">
            <strong style="color: #0f1f18; font-weight: 700;">{disp(wn)}</strong>
            <span style="font-weight: 700; color: #112019;">({ws:.2f})</span>
            <span style="color: #62756b; font-size: 13px; margin: 0 6px;">def.</span>
            <span style="color: #3b4d44;">{disp(ln)}</span>
            <span style="color: #55675e;">({ls:.2f})</span>
          </td>
        </tr>"""

    # 2. Playoff Seeds, Byes, and 6th-Seed Drama
    id_by_name = {v: k for k, v in names.items()}
    seed_of = {tid: i + 1 for i, tid in enumerate(seeds)}

    bye1_id, bye2_id = seeds[0], seeds[1]
    dave_id = id_by_name.get("David")
    mike_id = id_by_name.get("Michael")
    al_id = id_by_name.get("Al")
    dave_pf = pf[dave_id]
    mike_pf = pf[mike_id]
    mike_gap = dave_pf - mike_pf

    # Check Week 14 Mike vs Dave score
    mike_wk14, dave_wk14 = 0.0, 0.0
    for wn, ws, ln, ls in wk14_games:
        if {wn, ln} == {"Michael", "David"}:
            mike_wk14 = ws if wn == "Michael" else ls
            dave_wk14 = ls if wn == "Michael" else ws

    # Week 15 Winners Bracket matchups (non-bye)
    wk15_matchups = []
    for g in raw.get("schedule", []):
        if g.get("matchupPeriodId") == 15 and g.get("playoffTierType") == "WINNERS_BRACKET":
            h, a = g.get("home", {}), g.get("away", {})
            hid, aid = h.get("teamId"), a.get("teamId")
            if hid and aid:
                # Put higher seed (lower number) first
                if seed_of.get(hid, 99) > seed_of.get(aid, 99):
                    hid, aid = aid, hid
                wk15_matchups.append((hid, aid))
    wk15_matchups.sort(key=lambda pair: seed_of.get(pair[0], 99))

    matchup_cards = ""
    for hid, aid in wk15_matchups:
        hn, an = names[hid], names[aid]
        hs_seed, as_seed = seed_of[hid], seed_of[aid]
        this_yr, all_time = fmt_h2h_summary(hn, an, rec_data["h2h_all"], rec_data["h2h_2026"])
        # Determine who awaits the winner (3v6 winner plays #2; 4v5 winner plays #1)
        next_opp = disp(names[bye2_id]) if hs_seed == 3 else disp(names[bye1_id])
        next_seed = "#2" if hs_seed == 3 else "#1"
        matchup_cards += f"""
        <div style="background-color: #badccb; border-radius: 14px; padding: 16px 18px; margin-bottom: 14px;">
          <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 6px;">
            QUARTERFINAL &bull; WINNER FACES {next_seed} {next_opp.upper()}
          </div>
          <div style="font-family: Georgia, serif; font-size: 18px; font-weight: 800; color: #0f1f18; margin-bottom: 10px;">
            #{hs_seed} {disp(hn)} <span style="font-family: -apple-system, Arial, sans-serif; font-size: 12px; font-weight: 600; color: #3d5045;">({int(wins[hid])}-{int(losses[hid])}, {pf[hid]:.2f} PF)</span>
            <span style="color: #725624; font-size: 14px; margin: 0 4px;">vs.</span>
            #{as_seed} {disp(an)} <span style="font-family: -apple-system, Arial, sans-serif; font-size: 12px; font-weight: 600; color: #3d5045;">({int(wins[aid])}-{int(losses[aid])}, {pf[aid]:.2f} PF)</span>
          </div>
          <ul style="margin: 0; padding-left: 18px; color: #1a2e24; font-size: 14px; line-height: 1.6;">
            <li><strong>2026 Head-to-Head:</strong> {this_yr}</li>
            <li><strong>All-Time Head-to-Head:</strong> {all_time}</li>
          </ul>
        </div>"""

    # 3. All-Time Records Watch (2026 vs History)
    # Most Wins in a Season
    top_wins = rec_data["season_wins"]
    # Gary 2026 (12) tied Tom 2011 (12)
    best_26_wins = next(x for x in top_wins if x[2] == "2026")
    prev_best_wins = next(x for x in top_wins if x[2] != "2026")

    # Highest Season Points
    top_pts = rec_data["season_points"]
    best_26_pts = next(x for x in top_pts if x[2] == "2026")
    pts_rank_26 = top_pts.index(best_26_pts) + 1
    pts_rec_1 = top_pts[0]
    pts_rec_2 = top_pts[1]

    # Closest Margin
    closest_26 = next(x for x in rec_data["closest_margins"] if x[5] == "2026")
    closest_rec = rec_data["closest_margins"][0]

    # Highest Weekly Score
    wk_26 = next(x for x in rec_data["weekly_scores"] if x[2] == "2026")
    wk_rec = rec_data["weekly_scores"][0]

    # Largest Margin (skipping the 2012 162.16 benched-lineup game at index 0)
    margin_26 = next(x for x in rec_data["margins"] if x[5] == "2026")
    margin_rec = rec_data["margins"][1]

    records_items = f"""
        <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px;">
          <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #137333; text-transform: uppercase; margin-bottom: 4px;">
            🏆 RECORD TIED &bull; MOST REGULAR-SEASON WINS
          </div>
          <div style="font-size: 14px; line-height: 1.55; color: #1a2e24;">
            <strong>{disp(best_26_wins[1])}</strong> finished <strong>{best_26_wins[0]}-2</strong>, tying the all-time league record of <strong>{prev_best_wins[0]} wins</strong> set by <strong>{disp(prev_best_wins[1])}</strong> in {prev_best_wins[2]}.
          </div>
        </div>

        <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px;">
          <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 4px;">
            📈 #{pts_rank_26} ALL-TIME &bull; MOST POINTS IN A REGULAR SEASON
          </div>
          <div style="font-size: 14px; line-height: 1.55; color: #1a2e24;">
            <strong>{disp(best_26_pts[1])}</strong> scored <strong>{best_26_pts[0]:.2f} pts</strong> &mdash; the <strong>#{pts_rank_26}</strong> regular season in league history, finishing just <strong>{pts_rec_2[0] - best_26_pts[0]:.2f} pts</strong> behind #2 ({disp(pts_rec_2[1])}, {pts_rec_2[2]}: {pts_rec_2[0]:.2f}) and {pts_rec_1[0] - best_26_pts[0]:.2f} pts shy of the all-time record ({disp(pts_rec_1[1])}, {pts_rec_1[2]}: {pts_rec_1[0]:.2f}).
          </div>
        </div>

        <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px;">
          <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 4px;">
            ⚡ NEAR RECORD &bull; CLOSEST MARGIN OF VICTORY
          </div>
          <div style="font-size: 14px; line-height: 1.55; color: #1a2e24;">
            <strong>{disp(closest_26[1])}</strong> edged <strong>{disp(closest_26[2])}</strong> by <strong>{closest_26[0]:.2f} pts</strong> in Week {closest_26[6]} ({closest_26[3]:.2f}&ndash;{closest_26[4]:.2f}) &mdash; just <strong>{closest_26[0] - closest_rec[0]:.2f} pts</strong> off the all-time record of <strong>{closest_rec[0]:.2f} pts</strong>.
          </div>
        </div>

        <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px;">
          <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #55675e; text-transform: uppercase; margin-bottom: 4px;">
            OTHER ALL-TIME MARKS (SAFE FOR ANOTHER YEAR)
          </div>
          <div style="font-size: 13px; line-height: 1.55; color: #1a2e24;">
            &bull; <strong>Highest Weekly Score:</strong> {disp(wk_26[1])} led 2026 with {wk_26[0]:.2f} (Wk {wk_26[3]}), well short of the {wk_rec[0]:.2f} record ({disp(wk_rec[1])}, {wk_rec[2]}).<br>
            &bull; <strong>Largest Blowout:</strong> {disp(margin_26[1])} def. {disp(margin_26[2])} by {margin_26[0]:.2f} (Wk {margin_26[6]}), short of the {margin_rec[0]:.2f} record ({disp(margin_rec[1])}, {margin_rec[5]}).
          </div>
        </div>"""

    # 4. Final Standings Table
    standings_rows = ""
    for idx, tid in enumerate(seeds):
        s = idx + 1
        tag = ""
        if s <= 2:
            tag = ' <span style="background:#2ea043;color:#fff;font-size:9px;font-weight:800;padding:2px 5px;border-radius:4px;margin-left:4px;">BYE</span>'
        elif s == 6:
            tag = ' <span style="background:#9c7836;color:#fff;font-size:9px;font-weight:800;padding:2px 5px;border-radius:4px;margin-left:4px;">PTS SEED</span>'
        border = "2px dashed #9c7836" if s == 6 else "1px solid rgba(156, 120, 54, 0.2)"
        standings_rows += f"""
        <tr>
          <td style="padding: 8px 4px; border-bottom: {border}; font-weight: 700; color: #725624;">{s}</td>
          <td style="padding: 8px 4px; border-bottom: {border}; font-weight: 600; color: #0f1f18;">{disp(names[tid])}{tag}</td>
          <td style="padding: 8px 4px; border-bottom: {border}; text-align: center; color: #1a2e24;">{int(wins[tid])}-{int(losses[tid])}</td>
          <td style="padding: 8px 4px; border-bottom: {border}; text-align: right; font-weight: 600; color: #1a2e24;">{pf[tid]:.2f}</td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Regular Season Finale &amp; Playoff Preview</title>
</head>
<body style="background-color: #1e1f24; margin: 0; padding: 25px 12px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; -webkit-font-smoothing: antialiased;">
  <div style="max-width: 600px; margin: 0 auto;">

    <!-- Top Header -->
    <div style="text-align: center; margin-bottom: 24px; padding: 10px 0;">
      <div style="color: #d6a75c; font-size: 11px; font-weight: 800; letter-spacing: 3px; text-transform: uppercase; margin-bottom: 8px;">
        LEAGUE DISPATCH &bull; REGULAR SEASON FINALE
      </div>
      <h1 style="color: #ffffff; font-size: 26px; font-weight: 800; margin: 0 0 16px 0; letter-spacing: -0.5px;">
        Week 14 Recap &amp; Playoff Preview
      </h1>
      <div>
        <a href="https://gbaby1541.github.io/FantasyStatsApp/"
           style="display: inline-block; padding: 11px 22px; background-color: #2ea043; color: #ffffff; text-decoration: none; font-weight: 700; border-radius: 8px; font-size: 13px; letter-spacing: 0.5px;">
          Open Fantasy Companion App &rarr;
        </a>
      </div>
    </div>

    <!-- Week 14 Scoreboard -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      WEEK 14 FINAL SCORES
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 22px; margin-bottom: 22px;">
      <table style="width: 100%; border-collapse: collapse;">
        {scoreboard_rows}
      </table>
    </div>

    <!-- Playoff Bracket & 6th Seed Drama -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      THE PLAYOFF FIELD
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      <!-- First Round Byes -->
      <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px; margin-bottom: 14px;">
        <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #137333; text-transform: uppercase; margin-bottom: 6px;">
          🎟️ FIRST-ROUND BYES
        </div>
        <div style="font-size: 14px; line-height: 1.6; color: #1a2e24;">
          &bull; <strong>#1 {disp(names[bye1_id])}</strong> ({int(wins[bye1_id])}-{int(losses[bye1_id])}, {pf[bye1_id]:.2f} PF) &mdash; awaits the winner of #4 Gregory vs. #5 Justin.<br>
          &bull; <strong>#2 {disp(names[bye2_id])}</strong> ({int(wins[bye2_id])}-{int(losses[bye2_id])}, {pf[bye2_id]:.2f} PF) &mdash; awaits the winner of #3 Tim vs. #6 Dave.
        </div>
      </div>

      <!-- 6th Seed Points Drama -->
      <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px;">
        <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 6px;">
          🔥 THE 6TH-SEED POINTS DRAMA
        </div>
        <div style="font-size: 14px; line-height: 1.6; color: #1a2e24;">
          Because our 6th playoff spot goes to the highest-scoring team outside the top 5, <strong>Dave</strong> ({int(wins[dave_id])}-{int(losses[dave_id])}, <strong>{dave_pf:.2f} PF</strong>) punched the final ticket into the postseason! In a traditional record-only playoff format, <strong>Al</strong> ({int(wins[al_id])}-{int(losses[al_id])}, {pf[al_id]:.2f} PF) would have claimed that 6th spot instead.<br><br>
          Heartbreak of the week goes to <strong>Mike</strong> ({int(wins[mike_id])}-{int(losses[mike_id])}, <strong>{mike_pf:.2f} PF</strong>): even after beating Dave head-to-head in Week 14 ({mike_wk14:.2f}&ndash;{dave_wk14:.2f}), Mike came up just <strong>{mike_gap:.2f} points</strong> shy of stealing the 6th seed!
        </div>
      </div>
    </div>

    <!-- Playoff Matchup Previews -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      WEEK 15 PLAYOFF MATCHUPS
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      {matchup_cards}
    </div>

    <!-- All-Time Records Watch -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      ALL-TIME RECORDS WATCH (2011&ndash;2026)
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      {records_items}
    </div>

    <!-- League Payouts -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      LEAGUE PAYOUTS
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 22px; margin-bottom: 22px;">
      <table style="width: 100%; border-collapse: collapse; color: #1a2e24; font-size: 15px;">
        <tr>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-weight: 700; color: #0f1f18;">🥇 1st Place</td>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: right; font-weight: 800; color: #137333;">$325</td>
        </tr>
        <tr>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-weight: 700; color: #0f1f18;">🥈 2nd Place</td>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: right; font-weight: 800; color: #112019;">$150</td>
        </tr>
        <tr>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-weight: 700; color: #0f1f18;">🥉 3rd Place</td>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: right; font-weight: 800; color: #112019;">$75</td>
        </tr>
        <tr>
          <td style="padding: 9px 4px; font-weight: 700; color: #0f1f18;">🔥 Most Points <span style="font-size: 12px; font-weight: 600; color: #3d5045;">(Won by Gary &mdash; {pf[bye1_id]:.2f} PF)</span></td>
          <td style="padding: 9px 4px; text-align: right; font-weight: 800; color: #137333;">$50</td>
        </tr>
      </table>
    </div>

    <!-- Final Regular Season Standings -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      FINAL REGULAR SEASON STANDINGS
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 22px; margin-bottom: 22px;">
      <table style="width: 100%; border-collapse: collapse; color: #1a2e24; font-size: 14px;">
        <thead>
          <tr style="border-bottom: 2px solid #9c7836; text-align: left;">
            <th style="padding: 8px 4px; color: #725624; font-size: 11px; text-transform: uppercase; letter-spacing: 1px;">#</th>
            <th style="padding: 8px 4px; color: #725624; font-size: 11px; text-transform: uppercase; letter-spacing: 1px;">Owner</th>
            <th style="padding: 8px 4px; color: #725624; font-size: 11px; text-transform: uppercase; letter-spacing: 1px; text-align: center;">Record</th>
            <th style="padding: 8px 4px; color: #725624; font-size: 11px; text-transform: uppercase; letter-spacing: 1px; text-align: right;">PF</th>
          </tr>
        </thead>
        <tbody>
          {standings_rows}
        </tbody>
      </table>
    </div>

  </div>
</body>
</html>"""


def main():
    raw = swr.get_espn_data()
    names, wins, losses, pf, h2h_w, h2h_g, _ = sps.load_league(raw, 14)
    seeds = sps.current_seeds(wins, pf, h2h_w, h2h_g)
    history = load_history(raw)
    rec_data = compute_history_and_records(history)

    html = build_email_html(raw, names, wins, losses, pf, seeds, rec_data)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "playoff_preview_preview.html")
    with open(out, "w") as f:
        f.write(html)
    print(f"Preview written to {out}")

    if "--send" in sys.argv:
        swr.send_email("Week 14 Recap & Playoff Preview", html)


if __name__ == "__main__":
    main()

