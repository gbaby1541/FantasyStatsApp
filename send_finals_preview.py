"""Championship Finals & 3rd-Place Game "Tale of the Tape" Preview email.

Email subject: Championship Finals & 3rd-Place Preview

Includes Tale of the Tape for both Week 17 medal matchups:
- Championship Finals (#1 Gary vs. #6 Dave — $325 / $150)
- 3rd-Place Game (#2 Blair vs. #4 Gregory — $75)

Each Tale of the Tape shows:
- 2026 Record & Points (Regular Season)
- All-Time Head-to-Head record
- All-Time Playoff Head-to-Head record
- 2026 Head-to-Head result
- Every-Week W-L if they played each other every week this season (Weeks 1-16 & Reg. Season 1-14)
- Live Week 17 ESPN Projections & Key Projected Starters
- Matchup Prediction / Pick
"""
import os
import sys

# Default to Gary only unless --league is passed
if "--league" not in sys.argv:
    os.environ["TEST_EMAIL"] = os.environ.get("PLAYOFF_EMAIL_TO", "garybalkus@gmail.com")

import send_weekly_recap as swr  # noqa: E402
import send_playoff_scenarios as sps  # noqa: E402
import send_playoff_preview as spp  # noqa: E402


def get_week_scores(raw, names, max_week=16):
    wk_pts = {tid: {} for tid in names}
    for g in raw.get("schedule", []):
        wk = g.get("matchupPeriodId", 0)
        if not (1 <= wk <= max_week):
            continue
        for side in ("home", "away"):
            s = g.get(side) or {}
            tid = s.get("teamId")
            pts = s.get("totalPoints") or 0.0
            if tid in wk_pts and pts > 0:
                wk_pts[tid][wk] = pts
    return wk_pts


def get_week17_projections(rosters17):
    proj = {}
    top = {}
    for tid, entries in rosters17.items():
        tot, st = 0.0, []
        for e in entries:
            if e.get("lineupSlotId", 20) in (20, 21):
                continue
            p = e.get("playerPoolEntry", {}).get("player", {})
            pp = 0.0
            for s in p.get("stats", []):
                if s.get("scoringPeriodId") == 17 and s.get("statSourceId") == 1:
                    pp = s.get("appliedTotal", 0.0) or 0.0
                    break
            tot += pp
            st.append((p.get("fullName", "Unknown"), pp))
        st.sort(key=lambda x: x[1], reverse=True)
        proj[tid] = tot
        top[tid] = st[:2]
    return proj, top


def build_tale_card(
    badge,
    stakes,
    a_id,
    b_id,
    names,
    seed_of,
    wins,
    losses,
    pf,
    wk_pts,
    rec_data,
    proj17,
    top17,
    is_finals=True,
):
    a_raw, b_raw = names[a_id], names[b_id]
    a_nm, b_nm = spp.disp(a_raw), spp.disp(b_raw)
    a_seed, b_seed = seed_of[a_id], seed_of[b_id]

    pair = tuple(sorted([a_raw, b_raw]))
    h2h = rec_data["h2h_all"].get(pair, {a_raw: 0, b_raw: 0, "ties": 0, "po": {a_raw: 0, b_raw: 0}})
    wa, wb, ties = h2h.get(a_raw, 0), h2h.get(b_raw, 0), h2h.get("ties", 0)
    po_a, po_b = h2h.get("po", {}).get(a_raw, 0), h2h.get("po", {}).get(b_raw, 0)

    # Every-week W-L (Weeks 1-16 and Weeks 1-14)
    ew16_a = sum(1 for wk in range(1, 17) if wk_pts[a_id].get(wk, 0) > wk_pts[b_id].get(wk, 0))
    ew16_b = sum(1 for wk in range(1, 17) if wk_pts[b_id].get(wk, 0) > wk_pts[a_id].get(wk, 0))
    ew14_a = sum(1 for wk in range(1, 15) if wk_pts[a_id].get(wk, 0) > wk_pts[b_id].get(wk, 0))
    ew14_b = sum(1 for wk in range(1, 15) if wk_pts[b_id].get(wk, 0) > wk_pts[a_id].get(wk, 0))

    # 2026 H2H string
    games_26 = rec_data["h2h_2026"].get(pair, [])
    if games_26:
        parts = []
        for wk, hn, hs, an, as_ in sorted(games_26):
            if hs >= as_:
                parts.append(f"Wk {wk}: <strong>{spp.disp(hn)}</strong> def. {spp.disp(an)} ({hs:.2f}&ndash;{as_:.2f})")
            else:
                parts.append(f"Wk {wk}: <strong>{spp.disp(an)}</strong> def. {spp.disp(hn)} ({as_:.2f}&ndash;{hs:.2f})")
        h2h_26_str = "; ".join(parts)
    else:
        h2h_26_str = "Did not meet in 2026"

    all_time_a = f"{wa}&ndash;{wb}" + (f"&ndash;{ties}" if ties else "")
    all_time_b = f"{wb}&ndash;{wa}" + (f"&ndash;{ties}" if ties else "")
    po_str_a = f"{po_a}&ndash;{po_b}"
    po_str_b = f"{po_b}&ndash;{po_a}"

    pa_proj = proj17.get(a_id, 0.0)
    pb_proj = proj17.get(b_id, 0.0)
    a_top = ", ".join(f"{p} ({pts:.1f})" for p, pts in top17.get(a_id, []))
    b_top = ", ".join(f"{p} ({pts:.1f})" for p, pts in top17.get(b_id, []))

    # Prediction
    fav_nm, dog_nm = (a_nm, b_nm) if pa_proj >= pb_proj else (b_nm, a_nm)
    fav_p, dog_p = (pa_proj, pb_proj) if pa_proj >= pb_proj else (pb_proj, pa_proj)
    fav_ew, dog_ew = (ew16_a, ew16_b) if pa_proj >= pb_proj else (ew16_b, ew16_a)
    fav_w16 = wk_pts[a_id if pa_proj >= pb_proj else b_id].get(16, 0.0)
    dog_w16 = wk_pts[b_id if pa_proj >= pb_proj else a_id].get(16, 0.0)
    spread = fav_p - dog_p

    if is_finals:
        if spread >= 12:
            pred = (
                f"<strong>Pick: {fav_nm} wins the 2026 Championship</strong> (projected by ~{spread:.1f} pts). "
                f"{fav_nm} has owned this matchup all year ({fav_ew}&ndash;{dog_ew} if they played every week) and holds a "
                f"commanding {fav_p:.2f}&ndash;{dog_p:.2f} Week 17 projection edge. Still, don&rsquo;t count out {dog_nm}&rsquo;s "
                f"Cinderella run &mdash; after knocking off #3 Tim and #2 Blair, one more upset would cap off the wildest playoff run in league history."
            )
        else:
            pred = (
                f"<strong>Pick: {fav_nm} in a thriller</strong> (projected by ~{spread:.1f} pts). "
                f"Expect a tight Championship battle ({fav_p:.2f}&ndash;{dog_p:.2f}) with the $325 crown on the line."
            )
    else:
        if spread <= 5:
            pred = (
                f"<strong>Pick: {fav_nm} in a coin flip</strong> (projected by just {spread:.1f} pts). "
                f"These two are dead even in every-week scoring ({ew16_a}&ndash;{ew16_b}) and tied {po_a}&ndash;{po_b} in playoff history. "
                f"{fav_nm} gets the slight nod after putting up {fav_w16:.2f} in the semis compared to {dog_nm}&rsquo;s {dog_w16:.2f}, "
                f"but the $75 3rd-place prize is truly up for grabs."
            )
        else:
            pred = (
                f"<strong>Pick: {fav_nm} takes 3rd place</strong> (projected by ~{spread:.1f} pts, {fav_p:.2f}&ndash;{dog_p:.2f}) "
                f"to claim the $75 prize."
            )

    def tape_row(left, label, right, bold_left=False, bold_right=False):
        l_style = "font-weight:800;color:#137333;" if bold_left else "font-weight:600;color:#0f1f18;"
        r_style = "font-weight:800;color:#137333;" if bold_right else "font-weight:600;color:#0f1f18;"
        return f"""
        <tr>
          <td style="padding: 8px 6px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: left; font-size: 13.5px; {l_style}">{left}</td>
          <td style="padding: 8px 6px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: center; font-size: 11px; font-weight: 800; color: #725624; text-transform: uppercase; letter-spacing: 0.8px;">{label}</td>
          <td style="padding: 8px 6px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: right; font-size: 13.5px; {r_style}">{right}</td>
        </tr>"""

    tape_rows = (
        tape_row(f"{int(wins[a_id])}-{int(losses[a_id])}", "2026 Record", f"{int(wins[b_id])}-{int(losses[b_id])}", wins[a_id] > wins[b_id], wins[b_id] > wins[a_id])
        + tape_row(f"{pf[a_id]:.2f}", "2026 Points (Reg)", f"{pf[b_id]:.2f}", pf[a_id] > pf[b_id], pf[b_id] > pf[a_id])
        + tape_row(f"{pf[a_id]/14:.2f}", "2026 PPG", f"{pf[b_id]/14:.2f}", pf[a_id] > pf[b_id], pf[b_id] > pf[a_id])
        + tape_row(all_time_a, "All-Time H2H", all_time_b, wa > wb, wb > wa)
        + tape_row(po_str_a, "Playoff H2H", po_str_b, po_a > po_b, po_b > po_a)
        + tape_row(f"{ew16_a}&ndash;{ew16_b}", "Every-Week W-L (Wks 1-16)", f"{ew16_b}&ndash;{ew16_a}", ew16_a > ew16_b, ew16_b > ew16_a)
        + tape_row(f"{ew14_a}&ndash;{ew14_b}", "Every-Week W-L (Reg)", f"{ew14_b}&ndash;{ew14_a}", ew14_a > ew14_b, ew14_b > ew14_a)
        + tape_row(f"{pa_proj:.2f}", "Wk 17 Projection", f"{pb_proj:.2f}", pa_proj > pb_proj, pb_proj > pa_proj)
    )

    return f"""
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 24px;">
      <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 6px;">
        {badge} &bull; {stakes}
      </div>
      <div style="font-family: Georgia, serif; font-size: 21px; font-weight: 800; color: #0f1f18; margin-bottom: 14px; text-align: center;">
        #{a_seed} {a_nm} <span style="color: #725624; font-size: 15px; margin: 0 6px;">vs.</span> #{b_seed} {b_nm}
      </div>

      <!-- Tale of the Tape Table -->
      <div style="background-color: #badccb; border-radius: 12px; padding: 10px 14px; margin-bottom: 14px;">
        <div style="text-align: center; font-size: 10px; font-weight: 800; letter-spacing: 2px; color: #725624; text-transform: uppercase; margin-bottom: 6px;">
          TALE OF THE TAPE
        </div>
        <table style="width: 100%; border-collapse: collapse;">
          <thead>
            <tr style="border-bottom: 2px solid #9c7836;">
              <th style="padding: 6px; text-align: left; font-size: 13px; color: #0f1f18;">{a_nm}</th>
              <th style="padding: 6px; text-align: center; font-size: 10px; color: #725624; text-transform: uppercase;">Stat</th>
              <th style="padding: 6px; text-align: right; font-size: 13px; color: #0f1f18;">{b_nm}</th>
            </tr>
          </thead>
          <tbody>
            {tape_rows}
          </tbody>
        </table>
      </div>

      <!-- 2026 Meeting, Key Players & Prediction -->
      <div style="background-color: #badccb; border-radius: 12px; padding: 14px 16px;">
        <ul style="margin: 0; padding-left: 18px; color: #1a2e24; font-size: 13.5px; line-height: 1.6;">
          <li><strong>2026 Meeting:</strong> {h2h_26_str}</li>
          <li><strong>Key Projected Starters:</strong> {a_nm} ({a_top}) vs. {b_nm} ({b_top})</li>
          <li><strong>Prediction:</strong> {pred}</li>
        </ul>
      </div>
    </div>"""


def build_email_html(raw, names, wins, losses, pf, seeds, wk_pts, rec_data, proj17, top17):
    seed_of = {tid: i + 1 for i, tid in enumerate(seeds)}

    # Determine Finals & 3rd Place participants from Week 16 semifinal winners/losers
    winners, losers = [], []
    for g in raw.get("schedule", []):
        if g.get("matchupPeriodId") == 16 and g.get("playoffTierType") == "WINNERS_BRACKET":
            h, a = g.get("home") or {}, g.get("away") or {}
            hid, aid = h.get("teamId"), a.get("teamId")
            if not hid or not aid:
                continue
            hs, as_ = h.get("totalPoints") or 0.0, a.get("totalPoints") or 0.0
            if hs >= as_:
                winners.append(hid)
                losers.append(aid)
            else:
                winners.append(aid)
                losers.append(hid)

    winners.sort(key=lambda t: seed_of.get(t, 99))
    losers.sort(key=lambda t: seed_of.get(t, 99))

    finals_card = build_tale_card(
        "🏆 CHAMPIONSHIP FINALS",
        "1ST PLACE: $325 &bull; 2ND PLACE: $150",
        winners[0],
        winners[1],
        names,
        seed_of,
        wins,
        losses,
        pf,
        wk_pts,
        rec_data,
        proj17,
        top17,
        is_finals=True,
    )

    third_card = build_tale_card(
        "🥉 3RD-PLACE GAME",
        "3RD PLACE PRIZE: $75",
        losers[0],
        losers[1],
        names,
        seed_of,
        wins,
        losses,
        pf,
        wk_pts,
        rec_data,
        proj17,
        top17,
        is_finals=False,
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Championship Finals &amp; 3rd-Place Preview</title>
</head>
<body style="background-color: #1e1f24; margin: 0; padding: 25px 12px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; -webkit-font-smoothing: antialiased;">
  <div style="max-width: 600px; margin: 0 auto;">

    <!-- Top Header -->
    <div style="text-align: center; margin-bottom: 24px; padding: 10px 0;">
      <div style="color: #d6a75c; font-size: 11px; font-weight: 800; letter-spacing: 3px; text-transform: uppercase; margin-bottom: 8px;">
        CHAMPIONSHIP WEEK &bull; WEEK 17 PREVIEW
      </div>
      <h1 style="color: #ffffff; font-size: 26px; font-weight: 800; margin: 0 0 16px 0; letter-spacing: -0.5px;">
        Finals &amp; 3rd-Place Preview
      </h1>
      <div>
        <a href="https://gbaby1541.github.io/FantasyStatsApp/"
           style="display: inline-block; padding: 11px 22px; background-color: #2ea043; color: #ffffff; text-decoration: none; font-weight: 700; border-radius: 8px; font-size: 13px; letter-spacing: 0.5px;">
          Open Fantasy Companion App &rarr;
        </a>
      </div>
    </div>

    <!-- Championship Finals -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      THE CHAMPIONSHIP FINALS
    </div>
    {finals_card}

    <!-- 3rd Place Game -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      THE 3RD-PLACE GAME
    </div>
    {third_card}

  </div>
</body>
</html>"""


def main():
    raw = swr.get_espn_data()
    names, wins, losses, pf, h2h_w, h2h_g, _ = sps.load_league(raw, 14)
    seeds = sps.current_seeds(wins, pf, h2h_w, h2h_g)
    wk_pts = get_week_scores(raw, names, 16)
    history = spp.load_history(raw)
    rec_data = spp.compute_history_and_records(history)
    rosters17 = swr.get_week_rosters(17)
    proj17, top17 = get_week17_projections(rosters17)

    html = build_email_html(raw, names, wins, losses, pf, seeds, wk_pts, rec_data, proj17, top17)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "finals_preview.html")
    with open(out, "w") as f:
        f.write(html)
    print(f"Preview written to {out}")

    if "--send" in sys.argv:
        swr.send_email("Championship Finals & 3rd-Place Preview", html)


if __name__ == "__main__":
    main()
