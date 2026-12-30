"""Semifinals Recap (Week 16) & 2026 Regular Season Accolades (Weeks 1-14 only).

Email subject: Semifinals recap/Season accolades

Includes:
- Week 16 Semifinals Recap (both matchups, overperformers & underperformers vs projections)
- Week 17 Championship Finals & 3rd-Place Game matchup teaser
- 2026 Regular Season Accolades (Weeks 1-14 ONLY, strictly excluding playoffs):
    * Most Points
    * Biggest Win & Closest Win
    * Top Player at Each Position (QB, RB, WR, TE) and whose team they are on
    * Most Waiver Claims / Acquisitions
    * Extra accolades: Highest/Lowest Single-Week Score, Longest Win Streak,
      Toughest & Luckiest Schedule (Most/Fewest PA), Best Record
"""
import os
import sys
import requests

# Default to Gary only unless --league is passed
if "--league" not in sys.argv:
    os.environ["TEST_EMAIL"] = os.environ.get("PLAYOFF_EMAIL_TO", "garybalkus@gmail.com")

import send_weekly_recap as swr  # noqa: E402
import send_playoff_scenarios as sps  # noqa: E402
import send_playoff_preview as spp  # noqa: E402

POS_MAP = {1: "QB", 2: "RB", 3: "WR", 4: "TE"}


def fetch_reg_season_players_and_waivers(names):
    """Loop Weeks 1-14 to compute exact regular-season player points and waiver/FA claims."""
    cookies = {}
    if swr.ESPN_S2:
        cookies["espn_s2"] = swr.ESPN_S2
    if swr.SWID:
        cookies["swid"] = swr.SWID

    player_pts = {}  # pid -> {name, pos, pts, owner}
    reg_acq = {tid: 0 for tid in names}
    reg_waiver = {tid: 0 for tid in names}
    seen_tx = set()

    for wk in range(1, 15):
        url = (
            f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{swr.SEASON}"
            f"/segments/0/leagues/{swr.LEAGUE_ID}?view=mRoster&view=mTransactions2&scoringPeriodId={wk}"
        )
        d = requests.get(url, cookies=cookies).json()
        for t in d.get("teams", []):
            tid = t["id"]
            for e in t.get("roster", {}).get("entries", []):
                p = e.get("playerPoolEntry", {}).get("player", {})
                pid = p.get("id")
                pos = POS_MAP.get(p.get("defaultPositionId"))
                if not pos or not pid:
                    continue
                wk_pts = 0.0
                for s in p.get("stats", []):
                    if s.get("scoringPeriodId") == wk and s.get("statSourceId") == 0 and s.get("statSplitTypeId") == 1:
                        wk_pts = s.get("appliedTotal", 0.0) or 0.0
                        break
                rec = player_pts.setdefault(
                    pid,
                    {"name": p.get("fullName", "Unknown"), "pos": pos, "pts": 0.0, "owner": names.get(tid, "Unknown")},
                )
                rec["pts"] += wk_pts
                rec["owner"] = names.get(tid, "Unknown")
        for tx in d.get("transactions", []):
            tx_id = tx.get("id")
            if tx_id in seen_tx or tx.get("status") != "EXECUTED":
                continue
            seen_tx.add(tx_id)
            if tx.get("scoringPeriodId", 0) > 14:
                continue
            tid = tx.get("teamId")
            ttype = tx.get("type", "")
            if tid in reg_acq:
                if ttype in ("WAIVER", "FREEAGENT"):
                    reg_acq[tid] += 1
                if ttype == "WAIVER":
                    reg_waiver[tid] += 1

    pos_leaders = {}
    for pos in ("QB", "RB", "WR", "TE"):
        cands = [v for v in player_pts.values() if v["pos"] == pos]
        cands.sort(key=lambda x: x["pts"], reverse=True)
        pos_leaders[pos] = cands[0] if cands else None

    return pos_leaders, reg_acq, reg_waiver


def compute_reg_season_team_accolades(raw, names, wins, losses, pf):
    """Compute regular-season (Weeks 1-14 ONLY) team accolades."""
    pa = {tid: 0.0 for tid in names}
    games_by_team = {tid: [] for tid in names}  # list of (wk, won_bool)
    all_games = []
    all_scores = []

    for g in raw.get("schedule", []):
        if g.get("playoffTierType", "NONE") != "NONE":
            continue
        wk = g.get("matchupPeriodId", 0)
        if wk < 1 or wk > 14:
            continue
        h, a = g.get("home") or {}, g.get("away") or {}
        hid, aid = h.get("teamId"), a.get("teamId")
        if not hid or not aid:
            continue
        hs = h.get("totalPoints") or 0.0
        as_ = a.get("totalPoints") or 0.0
        if hs == 0 and as_ == 0:
            continue

        pa[hid] += as_
        pa[aid] += hs
        all_scores.append((hs, hid, wk, aid))
        all_scores.append((as_, aid, wk, hid))

        if hs > as_:
            all_games.append((hs - as_, hid, aid, hs, as_, wk))
            games_by_team[hid].append((wk, True))
            games_by_team[aid].append((wk, False))
        elif as_ > hs:
            all_games.append((as_ - hs, aid, hid, as_, hs, wk))
            games_by_team[aid].append((wk, True))
            games_by_team[hid].append((wk, False))
        else:
            games_by_team[hid].append((wk, False))
            games_by_team[aid].append((wk, False))

    # Longest win streak
    best_streak = (0, None, 0, 0)  # (len, tid, start_wk, end_wk)
    for tid, gl in games_by_team.items():
        gl.sort()
        cur, start_wk = 0, 0
        for wk, won in gl:
            if won:
                if cur == 0:
                    start_wk = wk
                cur += 1
                if cur > best_streak[0]:
                    best_streak = (cur, tid, start_wk, wk)
            else:
                cur = 0

    most_pf_tid = max(pf, key=lambda t: pf[t])
    most_pa_tid = max(pa, key=lambda t: pa[t])
    fewest_pa_tid = min(pa, key=lambda t: pa[t])

    return {
        "most_pf": (most_pf_tid, pf[most_pf_tid]),
        "biggest_win": max(all_games, key=lambda x: x[0]),
        "closest_win": min(all_games, key=lambda x: x[0]),
        "highest_week": max(all_scores, key=lambda x: x[0]),
        "lowest_week": min(all_scores, key=lambda x: x[0]),
        "most_pa": (most_pa_tid, pa[most_pa_tid]),
        "fewest_pa": (fewest_pa_tid, pa[fewest_pa_tid]),
        "longest_streak": best_streak,
    }


def get_week16_starter_deltas(rosters16, tid):
    """Return sorted list of (diff, name, actual, proj) for Week 16 starters."""
    rows = []
    for e in rosters16.get(tid, []):
        if e.get("lineupSlotId", 20) in (20, 21):
            continue
        p = e.get("playerPoolEntry", {}).get("player", {})
        act, proj = 0.0, 0.0
        for s in p.get("stats", []):
            if s.get("scoringPeriodId") == 16:
                if s.get("statSourceId") == 0:
                    act = s.get("appliedTotal", 0.0) or 0.0
                elif s.get("statSourceId") == 1:
                    proj = s.get("appliedTotal", 0.0) or 0.0
        rows.append((act - proj, p.get("fullName", "Unknown"), act, proj))
    rows.sort(reverse=True)
    return rows


def fmt_perf_summary(owner_disp, rows):
    """Format concise overperformer and underperformer bullets for a semifinalist."""
    over = [r for r in rows if r[0] >= 2.5][:2]
    under = [r for r in reversed(rows) if r[0] <= -4.0][:2]
    top_act = max(rows, key=lambda r: r[2]) if rows else None

    if over:
        over_str = ", ".join(f"<strong>{nm}</strong> ({act:.2f} pts, +{d:.1f} vs. proj)" for d, nm, act, _ in over)
    elif top_act:
        over_str = f"<strong>{top_act[1]}</strong> led the way with {top_act[2]:.2f} pts"
    else:
        over_str = "None"

    if under:
        under_str = ", ".join(f"<strong>{nm}</strong> ({act:.2f} pts, {d:.1f} vs. proj)" for d, nm, act, _ in under)
    else:
        under_str = "No major busts"

    return (
        f"<li><strong>{owner_disp} &mdash; Overperformers:</strong> {over_str}</li>"
        f"<li><strong>{owner_disp} &mdash; Underperformers:</strong> {under_str}</li>"
    )


def build_email_html(raw, names, wins, losses, pf, seeds, rosters16, accolades, pos_leaders, reg_acq, reg_waiver):
    seed_of = {tid: i + 1 for i, tid in enumerate(seeds)}

    # 1. Week 16 Semifinals
    semis = []
    for g in raw.get("schedule", []):
        if g.get("matchupPeriodId") == 16 and g.get("playoffTierType") == "WINNERS_BRACKET":
            h, a = g.get("home") or {}, g.get("away") or {}
            hid, aid = h.get("teamId"), a.get("teamId")
            if not hid or not aid:
                continue
            hs, as_ = h.get("totalPoints") or 0.0, a.get("totalPoints") or 0.0
            if hs >= as_:
                semis.append((hid, hs, aid, as_))
            else:
                semis.append((aid, as_, hid, hs))
    semis.sort(key=lambda x: min(seed_of.get(x[0], 99), seed_of.get(x[2], 99)))

    semi_cards = ""
    finalists = []
    third_place = []
    for idx, (wid, ws, lid, ls) in enumerate(semis, start=1):
        w_seed, l_seed = seed_of[wid], seed_of[lid]
        w_disp, l_disp = spp.disp(names[wid]), spp.disp(names[lid])
        finalists.append((w_seed, w_disp))
        third_place.append((l_seed, l_disp))

        margin = ws - ls
        upset_badge = (
            ' <span style="background:#d6a75c;color:#112019;font-size:10px;font-weight:800;padding:2px 6px;border-radius:4px;margin-left:6px;letter-spacing:0.5px;">UPSET</span>'
            if w_seed > l_seed else ""
        )
        w_rows = get_week16_starter_deltas(rosters16, wid)
        l_rows = get_week16_starter_deltas(rosters16, lid)
        w_proj_tot = sum(r[3] for r in w_rows)
        l_proj_tot = sum(r[3] for r in l_rows)

        semi_cards += f"""
        <div style="background-color: #badccb; border-radius: 14px; padding: 16px 18px; margin-bottom: 14px;">
          <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 6px;">
            SEMIFINAL {idx} &bull; WEEK 16 FINAL
          </div>
          <div style="font-family: Georgia, serif; font-size: 18px; font-weight: 800; color: #0f1f18; margin-bottom: 4px;">
            #{w_seed} {w_disp} <span style="color: #137333;">({ws:.2f})</span>
            <span style="color: #62756b; font-family: -apple-system, Arial, sans-serif; font-size: 13px; font-weight: 600; margin: 0 4px;">def.</span>
            #{l_seed} {l_disp} <span style="color: #3b4d44;">({ls:.2f})</span>{upset_badge}
          </div>
          <div style="font-size: 12px; color: #3d5045; margin-bottom: 10px;">
            {w_disp} wins by <strong>{margin:.2f} pts</strong> (Proj: {w_disp} {w_proj_tot:.1f} vs. {l_disp} {l_proj_tot:.1f}) and advances to the Championship Finals!
          </div>
          <ul style="margin: 0; padding-left: 18px; color: #1a2e24; font-size: 13.5px; line-height: 1.6;">
            {fmt_perf_summary(w_disp, w_rows)}
            {fmt_perf_summary(l_disp, l_rows)}
          </ul>
        </div>"""

    # Championship & 3rd Place Matchup Box
    fin_str = f"<strong>#{finalists[0][0]} {finalists[0][1]}</strong> vs. <strong>#{finalists[1][0]} {finalists[1][1]}</strong>" if len(finalists) == 2 else ""
    tp_str = f"<strong>#{third_place[0][0]} {third_place[0][1]}</strong> vs. <strong>#{third_place[1][0]} {third_place[1][1]}</strong>" if len(third_place) == 2 else ""

    # 2. Regular Season Accolades (Weeks 1-14 ONLY)
    mp_tid, mp_val = accolades["most_pf"]
    bw_margin, bw_w, bw_l, bw_ws, bw_ls, bw_wk = accolades["biggest_win"]
    cw_margin, cw_w, cw_l, cw_ws, cw_ls, cw_wk = accolades["closest_win"]
    hw_pts, hw_tid, hw_wk, hw_opp = accolades["highest_week"]
    lw_pts, lw_tid, lw_wk, lw_opp = accolades["lowest_week"]
    mpa_tid, mpa_val = accolades["most_pa"]
    fpa_tid, fpa_val = accolades["fewest_pa"]
    st_len, st_tid, st_s, st_e = accolades["longest_streak"]

    top_acq_tid = max(reg_acq, key=lambda t: reg_acq[t])
    top_acq_tot = reg_acq[top_acq_tid]
    top_acq_waiv = reg_waiver[top_acq_tid]
    top_acq_fa = top_acq_tot - top_acq_waiv

    pos_rows = ""
    for pos, icon in [("QB", "🎯"), ("RB", "🏃"), ("WR", "🙌"), ("TE", "🏈")]:
        pl = pos_leaders.get(pos)
        if not pl:
            continue
        pos_rows += f"""
        <tr>
          <td style="padding: 8px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-weight: 800; color: #725624; width: 52px;">{icon} {pos}</td>
          <td style="padding: 8px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); font-weight: 700; color: #0f1f18;">{pl['name']} <span style="font-weight: 500; color: #3d5045; font-size: 12.5px;">({spp.disp(pl['owner'])})</span></td>
          <td style="padding: 8px 4px; border-bottom: 1px solid rgba(156, 120, 54, 0.22); text-align: right; font-weight: 800; color: #137333;">{pl['pts']:.2f}</td>
        </tr>"""

    def accolade_card(emoji, title, body):
        return f"""
        <div style="background-color: #badccb; border-radius: 12px; padding: 13px 16px; margin-bottom: 10px;">
          <div style="font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: #725624; text-transform: uppercase; margin-bottom: 4px;">
            {emoji} {title}
          </div>
          <div style="font-size: 14px; line-height: 1.55; color: #1a2e24;">
            {body}
          </div>
        </div>"""

    accolades_html = (
        accolade_card(
            "🏆",
            "MOST POINTS (REGULAR SEASON)",
            f"<strong>{spp.disp(names[mp_tid])}</strong> &mdash; <strong>{mp_val:.2f} pts</strong> ({mp_val / 14:.2f} PPG, $50 prize winner)."
        )
        + accolade_card(
            "💥",
            "BIGGEST WIN",
            f"<strong>{spp.disp(names[bw_w])}</strong> def. {spp.disp(names[bw_l])} by <strong>{bw_margin:.2f} pts</strong> ({bw_ws:.2f}&ndash;{bw_ls:.2f}, Week {bw_wk})."
        )
        + accolade_card(
            "⚡",
            "CLOSEST WIN",
            f"<strong>{spp.disp(names[cw_w])}</strong> edged {spp.disp(names[cw_l])} by <strong>{cw_margin:.2f} pts</strong> ({cw_ws:.2f}&ndash;{cw_ls:.2f}, Week {cw_wk})."
        )
        + accolade_card(
            "🔄",
            "MOST WAIVER CLAIMS &amp; PICKUPS",
            f"<strong>{spp.disp(names[top_acq_tid])}</strong> led the league with <strong>{top_acq_tot} regular-season acquisitions</strong> ({top_acq_waiv} waiver claims, {top_acq_fa} free agent adds)."
        )
        + accolade_card(
            "🚀",
            "HIGHEST SINGLE-WEEK SCORE",
            f"<strong>{spp.disp(names[hw_tid])}</strong> &mdash; <strong>{hw_pts:.2f} pts</strong> in Week {hw_wk} (vs. {spp.disp(names[hw_opp])})."
        )
        + accolade_card(
            "🥄",
            "LOWEST SINGLE-WEEK SCORE (WOODEN SPOON)",
            f"<strong>{spp.disp(names[lw_tid])}</strong> &mdash; <strong>{lw_pts:.2f} pts</strong> in Week {lw_wk} (vs. {spp.disp(names[lw_opp])})."
        )
        + accolade_card(
            "🔥",
            "LONGEST WIN STREAK",
            f"<strong>{spp.disp(names[st_tid])}</strong> &mdash; <strong>{st_len} straight wins</strong> (Weeks {st_s}&ndash;{st_e}), finishing 12-2 to tie the all-time league record."
        )
        + accolade_card(
            "🥊",
            "TOUGHEST &amp; LUCKIEST SCHEDULES",
            f"<strong>Toughest (Most PA):</strong> {spp.disp(names[mpa_tid])} ({mpa_val:.2f} pts against, {mpa_val / 14:.1f} PPG).<br>"
            f"<strong>Luckiest (Fewest PA):</strong> {spp.disp(names[fpa_tid])} ({fpa_val:.2f} pts against, {fpa_val / 14:.1f} PPG)."
        )
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Semifinals recap/Season accolades</title>
</head>
<body style="background-color: #1e1f24; margin: 0; padding: 25px 12px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; -webkit-font-smoothing: antialiased;">
  <div style="max-width: 600px; margin: 0 auto;">

    <!-- Top Header -->
    <div style="text-align: center; margin-bottom: 24px; padding: 10px 0;">
      <div style="color: #d6a75c; font-size: 11px; font-weight: 800; letter-spacing: 3px; text-transform: uppercase; margin-bottom: 8px;">
        PLAYOFF DISPATCH &bull; WEEK 16 RECAP
      </div>
      <h1 style="color: #ffffff; font-size: 26px; font-weight: 800; margin: 0 0 16px 0; letter-spacing: -0.5px;">
        Semifinals Recap &amp; Season Accolades
      </h1>
      <div>
        <a href="https://gbaby1541.github.io/FantasyStatsApp/"
           style="display: inline-block; padding: 11px 22px; background-color: #2ea043; color: #ffffff; text-decoration: none; font-weight: 700; border-radius: 8px; font-size: 13px; letter-spacing: 0.5px;">
          Open Fantasy Companion App &rarr;
        </a>
      </div>
    </div>

    <!-- Semifinals Recap -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      SEMIFINALS RECAP (WEEK 16)
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      {semi_cards}
      <div style="background-color: #112019; color: #ffffff; border-radius: 12px; padding: 14px 16px; font-size: 13.5px; line-height: 1.6;">
        <div style="color: #d6a75c; font-size: 11px; font-weight: 800; letter-spacing: 1.5px; text-transform: uppercase; margin-bottom: 6px;">
          UP NEXT &bull; CHAMPIONSHIP WEEK (WEEK 17)
        </div>
        🏆 <strong>Championship Finals ($325 / $150):</strong> {fin_str}<br>
        🥉 <strong>3rd-Place Game ($75):</strong> {tp_str}
      </div>
    </div>

    <!-- Top Player at Each Position -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      2026 REGULAR SEASON POSITION MVPS (WEEKS 1&ndash;14)
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
        <thead>
          <tr style="border-bottom: 2px solid #9c7836; text-align: left;">
            <th style="padding: 6px 4px; color: #725624; font-size: 11px; text-transform: uppercase; letter-spacing: 1px;">Pos</th>
            <th style="padding: 6px 4px; color: #725624; font-size: 11px; text-transform: uppercase; letter-spacing: 1px;">Player (Owner)</th>
            <th style="padding: 6px 4px; color: #725624; font-size: 11px; text-transform: uppercase; letter-spacing: 1px; text-align: right;">Pts</th>
          </tr>
        </thead>
        <tbody>
          {pos_rows}
        </tbody>
      </table>
    </div>

    <!-- Season Accolades -->
    <div style="color: #d6a75c; font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin: 28px 0 12px 4px;">
      2026 REGULAR SEASON ACCOLADES (WEEKS 1&ndash;14 ONLY)
    </div>
    <div style="background-color: #cde8da; border-left: 5px solid #9c7836; border-radius: 12px; padding: 18px 20px; margin-bottom: 22px;">
      {accolades_html}
    </div>

  </div>
</body>
</html>"""


def main():
    raw = swr.get_espn_data()
    names, wins, losses, pf, h2h_w, h2h_g, _ = sps.load_league(raw, 14)
    seeds = sps.current_seeds(wins, pf, h2h_w, h2h_g)
    rosters16 = swr.get_week_rosters(16)
    accolades = compute_reg_season_team_accolades(raw, names, wins, losses, pf)
    pos_leaders, reg_acq, reg_waiver = fetch_reg_season_players_and_waivers(names)

    html = build_email_html(raw, names, wins, losses, pf, seeds, rosters16, accolades, pos_leaders, reg_acq, reg_waiver)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "semifinals_recap_preview.html")
    with open(out, "w") as f:
        f.write(html)
    print(f"Preview written to {out}")

    if "--send" in sys.argv:
        swr.send_email("Semifinals recap/Season accolades", html)


if __name__ == "__main__":
    main()

