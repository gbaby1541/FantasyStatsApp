"""Round 1 (Week 15) Playoff Recap & Round 2 (Week 16) Semifinals Preview email.

Includes:
- Round 1 (Week 15) Playoff Results + Bye-Week Check-In
- Round 2 (Week 16) Semifinals Preview:
    * 2026 Head-to-Head results
    * All-Time Head-to-Head history (including playoff H2H)
    * Live Week 16 ESPN projections & key projected starters
    * Matchup prediction / pick
- Championship & 3rd-Place Stakes + League Payouts ($325 / $150 / $75 / $50)
"""
import os
import sys

# Default to Gary only unless --league is passed
if "--league" not in sys.argv:
    os.environ["TEST_EMAIL"] = os.environ.get("PLAYOFF_EMAIL_TO", "garybalkus@gmail.com")

import send_weekly_recap as swr  # noqa: E402
import send_playoff_scenarios as sps  # noqa: E402
import send_playoff_preview as spp  # noqa: E402


def get_week16_top_starters(rosters16):
    """Return dict team_id -> list of (player_name, proj_pts) sorted desc for starters."""
    result = {}
    for tid, entries in rosters16.items():
        starters = []
        for e in entries:
            if e.get("lineupSlotId", 20) in (20, 21):
                continue
            p = e.get("playerPoolEntry", {}).get("player", {})
            p_proj = 0.0
            for s in p.get("stats", []):
                if s.get("scoringPeriodId") == 16 and s.get("statSourceId") == 1:
                    p_proj = s.get("appliedTotal", 0.0) or 0.0
                    break
            starters.append((p.get("fullName", "Unknown"), p_proj))
        starters.sort(key=lambda x: x[1], reverse=True)
        result[tid] = starters
    return result


def build_prediction(hn, an, h_seed, a_seed, h_proj, a_proj, h_wk15, a_wk15, h_pf, a_pf):
    """Generate a concise, stat-backed prediction for a semifinal matchup."""
    fav_n, dog_n = (hn, an) if h_proj >= a_proj else (an, hn)
    fav_p, dog_p = (h_proj, a_proj) if h_proj >= a_proj else (a_proj, h_proj)
    fav_w15, dog_w15 = (h_wk15, a_wk15) if h_proj >= a_proj else (a_wk15, h_wk15)
    spread = fav_p - dog_p

    if spread >= 15:
        return (
            f"<strong>Pick: {spp.disp(fav_n)}</strong> (by ~{spread:.1f} pts). "
            f"{spp.disp(fav_n)} enters as a heavy favorite after posting {fav_w15:.2f} in Week 15 and holding a "
            f"commanding {fav_p:.2f}&ndash;{dog_p:.2f} projection edge. {spp.disp(dog_n)} will need a ceiling game to pull the upset."
        )
    elif spread >= 7:
        return (
            f"<strong>Pick: {spp.disp(fav_n)}</strong> (by ~{spread:.1f} pts). "
            f"{spp.disp(fav_n)} holds a solid {fav_p:.2f}&ndash;{dog_p:.2f} projection edge, though {spp.disp(dog_n)} "
            f"(coming off {dog_w15:.2f} in Week 15) has enough firepower to keep it close."
        )
    else:
        return (
            f"<strong>Pick: {spp.disp(fav_n)} in a toss-up</strong> (projected by just {spread:.1f} pts). "
            f"With ESPN projecting a tight {fav_p:.2f}&ndash;{dog_p:.2f} battle, this one could come down to the final drive. "
            f"{spp.disp(fav_n)} posted {fav_w15:.2f} on their bye, while {spp.disp(dog_n)} has momentum after putting up {dog_w15:.2f} in Round 1."
        )


def compute_playoff_records(history):
    """Compute all-time WINNERS_BRACKET playoff records (2011-2025), excluding benched 0-pt games."""
    def fn(raw_name):
        n = swr.normalize_owner_name(raw_name)
        return n.split()[0] if n and n != "Unknown" else "Unknown"

    po_scores = []
    po_margins = []
    for year in sorted(history.keys()):
        if str(year) == "2026":
            continue
        ydata = history[year]
        if not ydata:
            continue
        members = {
            m["id"]: fn(f"{m.get('firstName', '')} {m.get('lastName', '')}")
            for m in ydata.get("members", [])
        }
        teams = {
            t["id"]: members.get(t.get("owners", [None])[0] if t.get("owners") else None, "Unknown")
            for t in ydata.get("teams", [])
        }
        for g in ydata.get("schedule", []):
            if g.get("playoffTierType", "NONE") != "WINNERS_BRACKET":
                continue
            h, a = g.get("home"), g.get("away")
            if not h or not a:
                continue
            hs, as_ = h.get("totalPoints") or 0.0, a.get("totalPoints") or 0.0
            if hs <= 0 or as_ <= 0:
                continue  # skip byes and benched 0-point games
            hn, an = teams.get(h.get("teamId"), "Unknown"), teams.get(a.get("teamId"), "Unknown")
            wk = g.get("matchupPeriodId", 0)
            po_scores.append((hs, hn, str(year), wk, an))
            po_scores.append((as_, an, str(year), wk, hn))
            if hs != as_:
                wn, ln, ws, ls = (hn, an, hs, as_) if hs > as_ else (an, hn, as_, hs)
                po_margins.append((ws - ls, wn, ln, ws, ls, str(year), wk))

    return {
        "highest_score": max(po_scores),
        "biggest_blowout": max(po_margins),
        "closest_game": min(po_margins),
    }


def build_email_html(raw, names, wins, losses, pf, seeds, rec_data, rosters16, po_records):
    seed_of = {tid: i + 1 for i, tid in enumerate(seeds)}
    top_starters = get_week16_top_starters(rosters16)

    # 1. Round 1 (Week 15) Results + Bye-Week Scores
    wk15_played = []
    wk15_scores = {}
    bye_scores = []
    for g in raw.get("schedule", []):
        if g.get("matchupPeriodId") != 15 or g.get("playoffTierType") != "WINNERS_BRACKET":
            continue
        h, a = g.get("home") or {}, g.get("away") or {}
        hid, aid = h.get("teamId"), a.get("teamId")
        hs = h.get("totalPoints", 0.0) or 0.0
        as_ = a.get("totalPoints", 0.0) or 0.0
        if hid:
            wk15_scores[hid] = hs
        if aid:
            wk15_scores[aid] = as_
        if hid and aid:
            if hs >= as_:
                wk15_played.append((hid, hs, aid, as_))
            else:
                wk15_played.append((aid, as_, hid, hs))
        elif hid:
            bye_scores.append((hid, hs))
        elif aid:
            bye_scores.append((aid, as_))

    wk15_played.sort(key=lambda x: seed_of.get(x[0], 99))
    bye_scores.sort(key=lambda x: seed_of.get(x[0], 99))

    r1_cards = ""
    for wid, ws, lid, ls in wk15_played:
        w_seed, l_seed = seed_of[wid], seed_of[lid]
        upset_badge = (
            ' <span style="background:#d6a75c;color:#112019;font-size:10px;font-weight:800;padding:2px 6px;border-radius:4px;margin-left:6px;letter-spacing:0.5px;">UPSET</span>'
            if w_seed > l_seed else ""
        )
        margin = ws - ls
        r1_cards += f"""
        <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px; margin-bottom: 12px;">
          <div style="font-size: 16px; color: #1a2e24; line-height: 1.5;">
            <strong style="color: #0f1f18;">#{w_seed} {spp.disp(names[wid])}</strong>
            <strong style="color: #137333;">({ws:.2f})</strong>
            <span style="color: #62756b; font-size: 13px; margin: 0 5px;">def.</span>
            <span style="color: #3b4d44;">#{l_seed} {spp.disp(names[lid])} ({ls:.2f})</span>{upset_badge}
          </div>
          <div style="font-size: 12px; color: #3d5045; margin-top: 4px;">
            {spp.disp(names[wid])} advances to the Semifinals by {margin:.2f} pts.
          </div>
        </div>"""

    bye_lines = " &nbsp;&bull;&nbsp; ".join(
        f"<strong>#{seed_of[tid]} {spp.disp(names[tid])}</strong>: {sc:.2f} pts"
        for tid, sc in bye_scores
    )

    # 2. Round 2 (Week 16) Semifinals Previews
    wk16_semis = []
    for g in raw.get("schedule", []):
        if g.get("matchupPeriodId") == 16 and g.get("playoffTierType") == "WINNERS_BRACKET":
            h, a = g.get("home") or {}, g.get("away") or {}
            hid, aid = h.get("teamId"), a.get("teamId")
            if hid and aid:
                hp = h.get("totalProjectedPointsLive", 0.0) or 0.0
                ap = a.get("totalProjectedPointsLive", 0.0) or 0.0
                if seed_of.get(hid, 99) > seed_of.get(aid, 99):
                    hid, aid, hp, ap = aid, hid, ap, hp
                wk16_semis.append((hid, hp, aid, ap))
    wk16_semis.sort(key=lambda x: seed_of.get(x[0], 99))

    semi_cards = ""
    for idx, (hid, hp, aid, ap) in enumerate(wk16_semis, start=1):
        hn, an = names[hid], names[aid]
        hs_seed, as_seed = seed_of[hid], seed_of[aid]
        this_yr, all_time = spp.fmt_h2h_summary(hn, an, rec_data["h2h_all"], rec_data["h2h_2026"])
        h_top = ", ".join(f"{p} ({pts:.1f})" for p, pts in top_starters.get(hid, [])[:2])
        a_top = ", ".join(f"{p} ({pts:.1f})" for p, pts in top_starters.get(aid, [])[:2])
        pred = build_prediction(
            hn, an, hs_seed, as_seed, hp, ap,
            wk15_scores.get(hid, 0.0), wk15_scores.get(aid, 0.0),
            pf[hid], pf[aid],
        )

        semi_cards += f"""
        <div style="background-color: #badccb; border-radius: 14px; padding: 16px 18px; margin-bottom: 14px;">
          <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 6px;">
            SEMIFINAL {idx} &bull; WEEK 16
          </div>
          <div style="font-family: Georgia, serif; font-size: 18px; font-weight: 800; color: #0f1f18; margin-bottom: 10px;">
            #{hs_seed} {spp.disp(hn)} <span style="font-family: -apple-system, Arial, sans-serif; font-size: 12px; font-weight: 600; color: #3d5045;">({int(wins[hid])}-{int(losses[hid])})</span>
            <span style="color: #725624; font-size: 14px; margin: 0 4px;">vs.</span>
            #{as_seed} {spp.disp(an)} <span style="font-family: -apple-system, Arial, sans-serif; font-size: 12px; font-weight: 600; color: #3d5045;">({int(wins[aid])}-{int(losses[aid])})</span>
          </div>

          <!-- Projection Bar -->
          <table style="width: 100%; border-collapse: collapse; background-color: #cde8da; border-radius: 8px; margin-bottom: 10px;">
            <tr>
              <td style="padding: 8px 12px; font-size: 13px; color: #0f1f18;">
                <strong>{spp.disp(hn)}</strong> proj: <strong>{hp:.2f}</strong>
              </td>
              <td style="padding: 8px 12px; font-size: 13px; color: #0f1f18; text-align: right;">
                <strong>{spp.disp(an)}</strong> proj: <strong>{ap:.2f}</strong>
              </td>
            </tr>
          </table>

          <ul style="margin: 0; padding-left: 18px; color: #1a2e24; font-size: 13.5px; line-height: 1.6;">
            <li><strong>2026 Head-to-Head:</strong> {this_yr}</li>
            <li><strong>All-Time Head-to-Head:</strong> {all_time}</li>
            <li><strong>Key Projected Starters:</strong> {spp.disp(hn)} ({h_top}) vs. {spp.disp(an)} ({a_top})</li>
            <li><strong>Prediction:</strong> {pred}</li>
          </ul>
        </div>"""

    gary_pf = pf[seeds[0]]

    # 3. Playoff Record Watch (2026 Round 1 vs All-Time WINNERS_BRACKET Records)
    r1_high_tid, r1_high_pts = max(
        ((wid, ws) for wid, ws, _, _ in wk15_played),
        key=lambda x: x[1],
    )
    r1_big = max(wk15_played, key=lambda x: x[1] - x[3])
    r1_big_margin = r1_big[1] - r1_big[3]
    r1_close = min(wk15_played, key=lambda x: x[1] - x[3])
    r1_close_margin = r1_close[1] - r1_close[3]

    rec_hi = po_records["highest_score"]        # (score, owner, year, wk, opp)
    rec_bo = po_records["biggest_blowout"]      # (margin, wn, ln, ws, ls, year, wk)
    rec_cl = po_records["closest_game"]         # (margin, wn, ln, ws, ls, year, wk)

    bye_high_tid, bye_high_pts = max(bye_scores, key=lambda x: x[1]) if bye_scores else (None, 0.0)
    bye_note = (
        f" (<strong>{spp.disp(names[bye_high_tid])}</strong> posted {bye_high_pts:.2f} on their bye, still {rec_hi[0] - bye_high_pts:.2f} pts shy)"
        if bye_high_tid and bye_high_pts > r1_high_pts else ""
    )

    po_watch_html = f"""
      <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px;">
        <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 4px;">
          🔥 HIGHEST PLAYOFF SCORE
        </div>
        <div style="font-size: 13.5px; line-height: 1.55; color: #1a2e24;">
          <strong>Record:</strong> <strong>{rec_hi[0]:.2f} pts</strong> by <strong>{spp.disp(rec_hi[1])}</strong> ({rec_hi[2]}, Wk {rec_hi[3]} vs. {spp.disp(rec_hi[4])}).<br>
          <strong>2026 Round 1:</strong> Not threatened &mdash; <strong>{spp.disp(names[r1_high_tid])}</strong> led active playoff games with <strong>{r1_high_pts:.2f} pts</strong> ({rec_hi[0] - r1_high_pts:.2f} pts shy){bye_note}.
        </div>
      </div>

      <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px;">
        <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 4px;">
          💥 BIGGEST PLAYOFF BLOWOUT
        </div>
        <div style="font-size: 13.5px; line-height: 1.55; color: #1a2e24;">
          <strong>Record:</strong> <strong>{rec_bo[0]:.2f} pts</strong> by <strong>{spp.disp(rec_bo[1])}</strong> def. {spp.disp(rec_bo[2])}, {rec_bo[3]:.2f}&ndash;{rec_bo[4]:.2f} ({rec_bo[5]}, Wk {rec_bo[6]}).<br>
          <strong>2026 Round 1:</strong> Safe &mdash; <strong>{spp.disp(names[r1_big[0]])}</strong> def. {spp.disp(names[r1_big[2]])} by <strong>{r1_big_margin:.2f} pts</strong> ({rec_bo[0] - r1_big_margin:.2f} pts shy).
        </div>
      </div>

      <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px;">
        <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 4px;">
          ⚡ CLOSEST PLAYOFF GAME
        </div>
        <div style="font-size: 13.5px; line-height: 1.55; color: #1a2e24;">
          <strong>Record:</strong> <strong>{rec_cl[0]:.2f} pts</strong> by <strong>{spp.disp(rec_cl[1])}</strong> def. {spp.disp(rec_cl[2])}, {rec_cl[3]:.2f}&ndash;{rec_cl[4]:.2f} ({rec_cl[5]}, Wk {rec_cl[6]}).<br>
          <strong>2026 Round 1:</strong> Not close &mdash; <strong>{spp.disp(names[r1_close[0]])}</strong> edged {spp.disp(names[r1_close[2]])} by <strong>{r1_close_margin:.2f} pts</strong> ({r1_close_margin - rec_cl[0]:.2f} pts off the record).
        </div>
      </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Round 1 Playoff Recap &amp; Semifinals Preview</title>
</head>
<body style="background-color: #1e1f24; margin: 0; padding: 25px 12px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; -webkit-font-smoothing: antialiased;">
  <div style="max-width: 600px; margin: 0 auto;">

    <!-- Top Header -->
    <div style="text-align: center; margin-bottom: 24px; padding: 10px 0;">
      <div style="color: #d6a75c; font-size: 11px; font-weight: 800; letter-spacing: 3px; text-transform: uppercase; margin-bottom: 8px;">
        PLAYOFF DISPATCH &bull; ROUND 2 SEMIFINALS
      </div>
      <h1 style="color: #ffffff; font-size: 26px; font-weight: 800; margin: 0 0 16px 0; letter-spacing: -0.5px;">
        Round 1 Recap &amp; Semifinals Preview
      </h1>
      <div>
        <a href="https://gbaby1541.github.io/FantasyStatsApp/"
           style="display: inline-block; padding: 11px 22px; background-color: #2ea043; color: #ffffff; text-decoration: none; font-weight: 700; border-radius: 8px; font-size: 13px; letter-spacing: 0.5px;">
          Open Fantasy Companion App &rarr;
        </a>
      </div>
    </div>

    <!-- Round 1 Results -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      ROUND 1 PLAYOFF RESULTS (WEEK 15)
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      {r1_cards}
      <div style="font-size: 12.5px; color: #3d5045; padding: 6px 4px 0;">
        <strong>Bye-Week Check-In:</strong> {bye_lines}
      </div>
    </div>

    <!-- Round 2 Semifinals Preview -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      ROUND 2 SEMIFINALS PREVIEW (WEEK 16)
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      {semi_cards}
    </div>

    <!-- Playoff Record Watch -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      PLAYOFF RECORD WATCH (2011&ndash;2026)
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      {po_watch_html}
    </div>

    <!-- Stakes & Payouts -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      WHAT&rsquo;S ON THE LINE &amp; PAYOUTS
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 22px; margin-bottom: 22px;">
      <p style="margin: 0 0 14px 0; font-size: 14px; line-height: 1.6; color: #1a2e24;">
        The <strong>winners</strong> of this week&rsquo;s semifinal matchups advance to the <strong>Championship Finals</strong> in Week 17 (guaranteed at least <strong>$150</strong>, playing for the <strong>$325</strong> top prize). The <strong>losers</strong> will square off in the <strong>3rd-Place Game</strong> for the <strong>$75</strong> 3rd-place prize.
      </p>
      <table style="width: 100%; border-collapse: collapse; color: #1a2e24; font-size: 15px;">
        <tr>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-weight: 700; color: #0f1f18;">🥇 1st Place (Champion)</td>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: right; font-weight: 800; color: #137333;">$325</td>
        </tr>
        <tr>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-weight: 700; color: #0f1f18;">🥈 2nd Place (Runner-Up)</td>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: right; font-weight: 800; color: #112019;">$150</td>
        </tr>
        <tr>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-weight: 700; color: #0f1f18;">🥉 3rd Place</td>
          <td style="padding: 9px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: right; font-weight: 800; color: #112019;">$75</td>
        </tr>
        <tr>
          <td style="padding: 9px 4px; font-weight: 700; color: #0f1f18;">🔥 Most Points <span style="font-size: 12px; font-weight: 600; color: #3d5045;">(Won by Gary &mdash; {gary_pf:.2f} PF)</span></td>
          <td style="padding: 9px 4px; text-align: right; font-weight: 800; color: #137333;">$50</td>
        </tr>
      </table>
    </div>

  </div>
</body>
</html>"""


def main():
    raw = swr.get_espn_data()
    names, wins, losses, pf, h2h_w, h2h_g, _ = sps.load_league(raw, 14)
    seeds = sps.current_seeds(wins, pf, h2h_w, h2h_g)
    history = spp.load_history(raw)
    rec_data = spp.compute_history_and_records(history)
    po_records = compute_playoff_records(history)
    rosters16 = swr.get_week_rosters(16)

    html = build_email_html(raw, names, wins, losses, pf, seeds, rec_data, rosters16, po_records)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "semifinals_preview.html")
    with open(out, "w") as f:
        f.write(html)
    print(f"Preview written to {out}")

    if "--send" in sys.argv:
        swr.send_email("Round 1 Playoff Recap & Semifinals Preview", html)


if __name__ == "__main__":
    main()

