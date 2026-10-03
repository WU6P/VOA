# Does VOACAP predict what the Reverse Beacon Network hears?

The engine is bit-identical to the Fortran, which proves the port and says
nothing about the physics.  This study checks VOACAP's *predictions* against
a month of real reception reports.

## Method

- **Transmitters: the 18 NCDXF/IARU beacons.** Each has a known site, sends
  100 W into a vertical, and works through 20/17/15/12/10 m every 3 minutes.
  That makes them a controlled source.
- **Receivers: RBN skimmers.** The data are the RBN daily archives of every
  spot (data.reversebeacon.net) for **September 2026**: 30 days, 126
  skimmers with grid squares, about 1.38 M eligible skimmer-days.
- **Observation unit: (beacon, skimmer, band, UTC hour).**
  - A day is eligible only if both of these hold:
    - some skimmer spotted the beacon on that band that day, so it was on
      the air;
    - this skimmer made at least 3 spots of anyone on that band in that
      hour, so it was awake.
  - Skimmer/band pairs are kept only if the skimmer spotted *some* NCDXF
    beacon on that band that month. That proves its passband covers the
    beacon frequency.
  - A day without a spot is therefore a real negative.
- **Prediction: VOACAP method 30** for every circuit, run with:
  - TX 0.1 kW into an isotrope, RX isotrope;
  - man-made noise 145 dBW and 3° minimum angle;
  - the month's SSN.

  From VOACAP's median SNR and decile deviations (the same normal model its
  REL uses), P(spotted) = P(SNR ≥ T). A single detection threshold T is
  fitted on half the skimmers, and **all scores are on the other half**.
- **Baselines.**
  - Climatology: the spot rate per band × hour.
  - Distance table: the spot rate per band × hour × 1000-km distance bin,
    learned from **August 2026**, so it's a fair forecast.
  - A logistic blend of VOACAP with the distance table.

```bash
python3 validate/rbn_beacons.py extract --month 202609      # needs validate/rbn/202609*.zip
node    validate/predict.mjs --month 202609 --ssn 87.6
python3 validate/rbn_beacons.py score   --month 202609      # -> REPORT_202609.md + SVGs
```

## Results (held-out skimmers, September 2026)

| model | AUC | Brier |
|---|---:|---:|
| VOACAP, SSN 87.6 (NOAA predicted smoothed) | 0.766 | 0.0562 |
| VOACAP, SSN 60.3 (observed monthly) | 0.771 | 0.0544 |
| climatology (band × hour) | 0.558 | 0.0514 |
| distance table from August | **0.859** | 0.0450 |
| VOACAP + August distance table | **0.876** | 0.0439 |

What it says:

1. **VOACAP ranks circuits worse than an empirical table.** At "which
   receiver will hear which beacon", last month's band × hour × distance
   table beats it (0.86 vs 0.77). So for "will I get through to *there*",
   recent RBN history is the better guide.
2. **VOACAP knows *when*.** Ranking the hours of the day within one circuit
   and band, it does best (AUC 0.68 vs 0.60 for the distance table and 0.53
   for climatology). On **10 m**, where everything hinges on the MUF, it
   beats the distance table outright (0.83 vs 0.72).
3. **It adds information the table lacks.** The blend improves on the best
   empirical baseline (0.876 vs 0.859, and Brier drops too).
4. **It is overconfident.** When VOACAP says 75–90%, the beacon was heard
   on only about a third of the days (figure). Part of that is the receiver:
   skimmers differ in antenna, noise and decoder.
5. **Absolute SNR is weak.** RBN's reported dB correlates only r ≈ 0.08 with
   VOACAP's median SNR, and that sample is conditioned on reception. Use
   VOACAP's SNR as a ranking, not a level.
6. **SSN choice matters a little.** The observed monthly SSN (60.3) beat
   NOAA's predicted smoothed value (87.6) on every metric.

![calibration](reliability_202609_ssn87.6.svg)

The full tables, per band and per SSN, are in `REPORT_202609.md`.

## Caveats

- One month and one solar-cycle phase.
- Skimmer antennas are unknown, so isotropes were assumed.
- RBN hours are 60-minute bins, while VOACAP's hour is a point. The +1 h
  shift is marginally better (0.776 vs 0.771).
- Beacon power steps to 10/1/0.1 W after the callsign; only the 100 W part
  identifies the station.
- Skimmer coverage is concentrated in Europe and North America.
