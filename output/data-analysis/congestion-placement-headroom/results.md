# Congestion placement results

All 120 replays completed. Native parity and matched counts, arrivals, service draws and cohorts passed.

| Workload | Congested wins over both controls |
|---|---|
| 650.vid | 0/3 |
| 660.map-reduce | 0/3 |
| 680.excamera | 1/3 |
| 690.ml | 1/3 |

Gate stopped training. Two wins within one workload were required.

Wall time 1677.0 s, CPU 6695.3 s.

## Qualifying congested cases
- 690.ml seed 12131 callback 8, 4 queued tasks. P99 seconds {'anchor': 46.64324098194971, 'balanced': 46.61167828219268, 'locality': 39.586316915023396, 'native': 46.64324098194971, 'pressure': 46.59491064248259, 'simple': 40.490136320938255}. Best additional choice locality.
- 680.excamera seed 12110 callback 4, 1 queued tasks. P99 seconds {'anchor': 141.71860865607005, 'balanced': 142.12277991265174, 'locality': 138.23580771118318, 'native': 141.71860865607005, 'pressure': 143.9009210614439, 'simple': 142.380235520772}. Best additional choice locality.

These are hindsight choices on consumed development rows. The study changes one callback before F7 continues. Controls and all paired metrics are in report.json. The report script corrects the result filename lookup for later callbacks.
