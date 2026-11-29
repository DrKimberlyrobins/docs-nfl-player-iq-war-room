# November 29, 2026 pregame research and verification

The NFL schedule confirms ten Sunday games and the flex-adjusted kickoffs. The quarterback names below reflect the nflverse depth chart and ESPN injury report used by the board. These were early pregame projections. NFL and Reuters reported DJ Uiagalelei and Tommy DeVito as the planned starters for Chargers–Patriots. NFL reporting ruled Justin Herbert, Carson Beck and Brock Purdy out.

| Kickoff CT | Matchup | Away projected QB (pass attempts) | Home projected QB (pass attempts) | Availability to monitor |
|---|---|---|---|---|
| 12:00 PM | NO at CIN | Tyler Shough (36.1) | Joe Burrow (36.5) | Juwan Johnson out, Noah Fant questionable, Andrei Iosivas questionable |
| 12:00 PM | BAL at HOU | Jacoby Brissett (34.5) | C.J. Stroud (32.4) | Brevin Jordan out, Kayshon Boutte out |
| 12:00 PM | NYG at IND | J.J. McCarthy (27.0) | Anthony Richardson Sr. (—) | Will Mallory out, Drew Ogletree questionable, Seth McGowan out |
| 12:00 PM | TEN at JAX | Cam Ward (32.6) | Trevor Lawrence (35.0) | Parker Washington out, Bhayshul Tuten out |
| 12:00 PM | NYJ at MIA | Geno Smith (27.5) | Kyle McCord (—) | Omar Cooper Jr. out, Jared Wayne out |
| 12:00 PM | ATL at MIN | Michael Penix Jr. (31.0) | Kirk Cousins (32.8) | Zachariah Branch out, Jahan Dotson out, Jordan Addison out |
| 3:05 PM | NE at LAC | Tommy DeVito (—) | DJ Uiagalelei (—) | Justin Herbert out, David Njoku questionable, Brenen Thompson doubtful |
| 3:25 PM | WAS at ARI | Jayden Daniels (31.9) | Josh Johnson (—) | Carson Beck out, Hunter Long questionable |
| 3:25 PM | SEA at SF | Sam Darnold (33.3) | Mac Jones (—) | Brock Purdy out, Jordan Watkins out, Mike Evans questionable |
| 7:20 PM | LV at CLE | Fernando Mendoza (—) | Deshaun Watson (32.8) | Brock Bowers questionable, Denzel Boston questionable |

The early capture began at 2:49 AM CT and archived **588 market projections across 10 games**. The latest completed stat date was 2026-11-27. An em dash indicates the player did not meet the minimum of three usable QB appearances with at least 15 attempts. The player cards contain historical samples, recent snap share, matchup allowances, roster and injury notes, and expandable game logs.

## Historical validation

Lower mean absolute error is better. Relative skill compares holdout error with the season-average baseline. Positive values favor the selected model. The holdout begins at Week 9.

| Market | Selected model | Holdout n | Model MAE | Baseline MAE | Relative skill |
|---|---|---:|---:|---:|---:|
| Interceptions | opportunity | 82 | 0.655 | 0.685 | +4.4% |
| Rushing attempts | opportunity | 313 | 3.019 | 3.100 | +2.6% |
| Pass completions | opportunity | 82 | 4.656 | 4.756 | +2.1% |
| Pass attempts | opportunity | 82 | 7.595 | 7.686 | +1.2% |
| Rushing yards | opportunity | 313 | 17.298 | 17.414 | +0.7% |
| Targets | opportunity | 836 | 1.626 | 1.630 | +0.2% |
| Passing touchdowns | recent5 | 82 | 1.035 | 1.030 | -0.5% |
| Receptions | opportunity | 836 | 1.234 | 1.227 | -0.6% |
| Passing yards | opportunity | 82 | 63.782 | 63.243 | -0.9% |
| Receiving yards | opportunity | 836 | 16.972 | 16.798 | -1.0% |

## Status and open requirements

- GitHub Actions published the new public site on November 29, 2026. The published page, JavaScript, stylesheet and data endpoint were verified. The public data contained all 10 Sunday games, 10 early receipt files and 588 archived projections. The deployment workflow completed successfully. Desktop and mobile interaction checks passed locally. The headless browser could not load the public URL directly from the test environment.
- No verified Kambi player-prop feed was available. Kambi acquisition and timestamped lines, current-line hit rates, probability and break-even edges, probability calibration, and the confidence-based Top 10 are incomplete. The board retains independent point projections.
- The application displays play volume, possessions, dropback share by score state, opposing opportunities, sack rate, team and position allowances, roster and injury information and prior snap share. It has no validated pressure-rate feed, weather impact, measured tempo per minute, or quantified mid-game injury and script attribution. Leading and trailing player rows are observed opportunity counts.
- Forecasts show historical variability through standard deviation. Prediction intervals and probability confidence are not calibrated. The model does not quantify new personnel, coaching or injury effects beyond player eligibility and role filters. Recent snap share is a historical indicator. It is not a validated snap-share forecast.
- The application uses nflverse and ESPN as automated feeds. NFL official reporting, Reuters and independent lineup sources were used in the slate cross-check. NFL Next Gen Stats and RotoWire are not integrated feeds. Historical opponent and player splits currently cover the 2026 season. Prior finalized games in the rolling schedule show scores where available. The receipt archive retains forecasted editions.
- The refresh parsed 3,761 completed player-game rows. All ten early receipt files matched their original SHA-256 digests on a subsequent live-data refresh. Internal grading assertions checked wins, result deduplication and opportunity/efficiency arithmetic. Real Sunday postgame grading remains unverified. Local Chromium at 1440 px and 390 px passed slate navigation, player search, expandable game logs, the ten-market dashboard and receipt print CSS.

## Sources

- [NFL Week 12 schedule and flex changes](https://www.nfl.com/news/week-12-schedule-change)
- [NFL Week 12 injury report](https://www.nfl.com/news/nfl-week-12-injury-report-2026-season)
- [Reuters on Uiagalelei and DeVito](https://www.reuters.com/sports/chargers-justin-herbert-ruled-out-dj-uiagalelei-make-first-start--flm-2026-11-28/)
- [ESPN-derived Week 12 depth chart research](https://www.scoresandstats.com/blog/nfl-depth-charts/)
- [nflverse data releases](https://github.com/nflverse/nflverse-data/releases)
- [ESPN Nov. 29 scoreboard feed](https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates=20261129)
- [ESPN injury feed](https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries)

