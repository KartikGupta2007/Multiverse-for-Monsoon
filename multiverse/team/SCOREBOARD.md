# Scoreboard (written by `python -m eval.run`; points are OUR ESTIMATE)

## Sweep #51 (val only; trained on the RTX 5060; scored with eval.run)

Same-config retraining noise: A_base (= v0 settings) scored 56.5 raw vs 52.4 for v0 on the Mac, so single-model differences under ~4 points are noise. Ensembles change far less between members.

**Single models** (raw = as trained; +cal = with its own rain factor from eval.rain_calibration)

| Name | Flags | Gate | Est. pts /70 | Mean SS event / random | CSI skill event / random | Blur pts (tp var d8 event / random) | Shock pts | Max shock \|Δ\|/std | Day-4 skill vs persistence |
|---|---|---|---|---|---|---|---|---|---|
| A_base | (none) | PASS | 56.5 | 0.125 / 0.116 | 0.021 / 0.031 | 9.6 (0.29 / 0.36) | 13.9 | 4.32 | 0.230 / 0.253 |
| A_base +cal | (none) | PASS | 68.0 | 0.128 / 0.116 | 0.096 / 0.097 | 10.0 (0.75 / 0.91) | 13.5 | 5.77 | 0.236 / 0.259 |
| B_tpw2 | --tp-weight 2 | PASS | 50.3 | 0.114 / 0.114 | -0.003 / 0.021 | 9.2 (0.20 / 0.23) | 12.8 | 5.83 | 0.236 / 0.251 |
| B_tpw2 +cal | --tp-weight 2 | PASS | 67.0 | 0.117 / 0.116 | 0.103 / 0.100 | 10.0 (0.62 / 0.71) | 12.8 | 5.83 | 0.241 / 0.259 |
| C_heavy2 | --heavy-weight 2 | PASS | 66.3 | 0.111 / 0.116 | 0.128 / 0.100 | 10.0 (0.62 / 0.71) | 13.5 | 7.06 | 0.247 / 0.261 |
| C_heavy2 +cal | --heavy-weight 2 | PASS | 66.4 | 0.112 / 0.115 | 0.139 / 0.103 | 10.0 (0.75 / 0.86) | 13.5 | 7.06 | 0.248 / 0.262 |
| D_heavy4 | --heavy-weight 4 | PASS | 63.3 | 0.099 / 0.111 | 0.157 / 0.116 | 10.0 (0.76 / 0.76) | 13.5 | 3.96 | 0.242 / 0.252 |
| D_heavy4 +cal | --heavy-weight 4 | PASS | 63.4 | 0.099 / 0.112 | 0.158 / 0.113 | 10.0 (0.68 / 0.69) | 13.5 | 3.96 | 0.241 / 0.251 |
| E_var01 | --var-weight 0.1 | PASS | 61.0 | 0.125 / 0.116 | 0.051 / 0.045 | 9.9 (0.38 / 0.38) | 13.5 | 7.84 | 0.242 / 0.255 |
| E_var01 +cal | --var-weight 0.1 | PASS | 68.5 | 0.127 / 0.115 | 0.130 / 0.096 | 10.0 (0.91 / 0.91) | 13.5 | 7.84 | 0.248 / 0.261 |
| F_var03 | --var-weight 0.3 | PASS | 61.3 | 0.116 / 0.117 | 0.061 / 0.047 | 10.0 (0.47 / 0.47) | 13.1 | 5.05 | 0.240 / 0.257 |
| F_var03 +cal | --var-weight 0.3 | PASS | 66.6 | 0.115 / 0.115 | 0.128 / 0.112 | 10.0 (1.05 / 1.05) | 12.8 | 6.21 | 0.243 / 0.262 |
| H_w128 | --width 128 --heavy-weight 2 --var-weight 0.1 | PASS | 66.7 | 0.110 / 0.120 | 0.116 / 0.113 | 10.0 (0.55 / 0.64) | 14.2 | 4.67 | 0.237 / 0.264 |
| H_w128 +cal | --width 128 --heavy-weight 2 --var-weight 0.1 | PASS | 66.4 | 0.110 / 0.118 | 0.134 / 0.119 | 10.0 (0.67 / 0.77) | 13.9 | 5.13 | 0.239 / 0.265 |

**As a 3rd member of the shipped ensemble (v0cal + G)**

| Name | Members | Gate | Est. pts /70 | Mean SS event / random | CSI skill event / random | Blur pts (tp var d8 event / random) | Shock pts | Max shock \|Δ\|/std | Day-4 skill vs persistence |
|---|---|---|---|---|---|---|---|---|---|
| current | v0cal + G | PASS | 68.2 | 0.136 / 0.137 | 0.098 / 0.101 | 10.0 (0.60 / 0.78) | 13.5 | 5.74 | 0.250 / 0.272 |
| A_base_raw | v0cal + G + A_base (raw) | PASS | 67.3 | 0.139 / 0.135 | 0.092 / 0.087 | 10.0 (0.48 / 0.62) | 13.5 | 5.27 | 0.247 / 0.269 |
| A_base_cal | v0cal + G + A_base (+cal) | PASS | 68.4 | 0.139 / 0.135 | 0.100 / 0.098 | 10.0 (0.64 / 0.82) | 13.5 | 5.27 | 0.249 / 0.270 |
| B_tpw2_raw | v0cal + G + B_tpw2 (raw) | PASS | 66.1 | 0.138 / 0.138 | 0.084 / 0.085 | 10.0 (0.44 / 0.55) | 13.5 | 5.77 | 0.252 / 0.271 |
| B_tpw2_cal | v0cal + G + B_tpw2 (+cal) | PASS | 68.5 | 0.138 / 0.137 | 0.103 / 0.102 | 10.0 (0.60 / 0.74) | 13.5 | 5.77 | 0.253 / 0.272 |
| C_heavy2_raw | v0cal + G + C_heavy2 (raw) | PASS | 68.5 | 0.135 / 0.136 | 0.111 / 0.103 | 10.0 (0.60 / 0.75) | 13.5 | 6.18 | 0.254 / 0.272 |
| C_heavy2_cal | v0cal + G + C_heavy2 (+cal) | PASS | 68.5 | 0.135 / 0.136 | 0.117 / 0.105 | 10.0 (0.64 / 0.80) | 13.5 | 6.18 | 0.254 / 0.272 |
| D_heavy4_raw | v0cal + G + D_heavy4 (raw) | PASS | 68.9 | 0.136 / 0.137 | 0.126 / 0.106 | 10.0 (0.63 / 0.77) | 13.9 | 4.52 | 0.255 / 0.270 |
| D_heavy4_cal | v0cal + G + D_heavy4 (+cal) | PASS | 68.9 | 0.136 / 0.137 | 0.121 / 0.105 | 10.0 (0.61 / 0.74) | 13.9 | 4.52 | 0.255 / 0.270 |
| E_var01_raw | v0cal + G + E_var01 (raw) | PASS | 68.5 | 0.141 / 0.137 | 0.100 / 0.085 | 10.0 (0.50 / 0.63) | 13.5 | 6.44 | 0.253 / 0.271 |
| E_var01_cal | v0cal + G + E_var01 (+cal) | PASS | 68.5 | 0.141 / 0.136 | 0.115 / 0.097 | 10.0 (0.67 / 0.81) | 13.5 | 6.44 | 0.254 / 0.272 |
| F_var03_raw | v0cal + G + F_var03 (raw) | PASS | 68.5 | 0.139 / 0.138 | 0.102 / 0.089 | 10.0 (0.54 / 0.66) | 13.5 | 5.18 | 0.253 / 0.272 |
| F_var03_cal | v0cal + G + F_var03 (+cal) | PASS | 68.5 | 0.139 / 0.137 | 0.115 / 0.103 | 10.0 (0.71 / 0.86) | 13.5 | 5.25 | 0.254 / 0.273 |
| H_w128_raw | v0cal + G + H_w128 (raw) | PASS | 68.9 | 0.140 / 0.142 | 0.112 / 0.108 | 10.0 (0.57 / 0.72) | 13.9 | 4.02 | 0.254 / 0.276 |
| H_w128_cal | v0cal + G + H_w128 (+cal) | PASS | 68.9 | 0.140 / 0.142 | 0.119 / 0.112 | 10.0 (0.60 / 0.76) | 13.9 | 4.02 | 0.255 / 0.277 |

## All runs (one row per `python -m eval.run`)

| Time (UTC) | Commit | Model | Split | Gate | Est. pts /70 | SS event | SS random | d4 vs persist | CSI skill | Blur pts | Shock pts | 10-step s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-26 09:54 | f70b592 | eval.baselines:persistence | val | FAIL | 19.6 | -0.178 | -0.149 | 0.000 | -0.029 | 8.3 | 11.2 | 0.000 |
| 2026-11-26 09:54 | f70b592 | eval.baselines:climatology_forecast | val | FAIL | 9.6 | -0.031 | -0.057 | 0.145 | -0.092 | 9.6 | 0.0 | 0.000 |
| 2026-11-26 10:25 | a3f535d-dirty | monsoon-cnn-v0 | val | PASS | 52.4 | 0.128 | 0.119 | 0.242 | -0.015 | 9.2 | 13.1 | 0.027 |
| 2026-11-26 10:25 | a3f535d-dirty | monsoon-cnn-v0 | val | PASS | 52.4 | 0.128 | 0.119 | 0.242 | -0.015 | 9.2 | 13.1 | 0.027 |
| 2026-11-26 10:30 | fa22543-dirty | monsoon-cnn-v0 | val | PASS | 66.7 | 0.132 | 0.121 | 0.247 | 0.088 | 10.0 | 13.5 | 0.181 |
| 2026-11-26 10:31 | ab1910e-dirty | monsoon-cnn-v0-cal | val | PASS | 66.7 | 0.132 | 0.121 | 0.247 | 0.088 | 10.0 | 13.5 | 0.175 |
| 2026-11-26 10:32 | ab1910e-dirty | monsoon-cnn-v0-cal | val | PASS | 66.7 | 0.132 | 0.121 | 0.247 | 0.088 | 10.0 | 13.5 | 0.189 |
| 2026-11-26 10:38 | 870c597-dirty | monsoon-cnn-v0-cal | val | PASS | 66.7 | 0.132 | 0.121 | 0.247 | 0.088 | 10.0 | 13.5 | 0.147 |
| 2026-11-26 10:53 | eff8547-dirty | monsoon-cnn-ens2 | val | PASS | 68.2 | 0.136 | 0.137 | 0.250 | 0.098 | 10.0 | 13.5 | 0.055 |
| 2026-11-26 11:07 | ca24e2d | ens3-v0cal-G-H_w128 | val | PASS | 68.9 | 0.140 | 0.142 | 0.255 | 0.119 | 10.0 | 13.9 | 0.099 |
| 2026-11-26 11:42 | 8b50cd6 | monsoon-cnn-ens3 | test | PASS | 65.1 | 0.186 | 0.127 | 0.390 | 0.077 | 10.0 | 13.5 | 0.145 |
| 2026-11-26 14:33 | d85b770 | ens4-rejected-Gs1 | val | PASS | 68.9 | 0.143 | 0.144 | 0.256 | 0.110 | 10.0 | 13.9 | 0.122 |
