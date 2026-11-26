"""Plotly maps for the 6 channels, with a day slider and play button (animation frames)."""
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Display units only; arrays stay physical (K, Pa) everywhere else.
CHANNELS = [
    # name, title, display unit, convert, colour scale, centred on zero
    ("t2m", "Temperature 2 m", "°C", lambda a: a - 273.15, "RdYlBu_r", False),
    ("tp", "Rain", "mm/day", lambda a: a, "Blues", False),
    ("u10", "Wind east-west 10 m", "m/s", lambda a: a, "RdBu_r", True),
    ("v10", "Wind north-south 10 m", "m/s", lambda a: a, "RdBu_r", True),
    ("msl", "Sea-level pressure", "hPa", lambda a: a / 100.0, "Viridis", False),
    ("tcwv", "Water vapour column", "kg/m²", lambda a: a, "YlGnBu", False),
]
ARROW_EVERY = 2  # one wind arrow per 2 cells, so arrows stay readable on a 32 x 36 grid


def coastline(lat, lon, lsm) -> tuple[list, list]:
    """Line segments along the land-sea boundary (cell edges where the mask flips), None-separated."""
    land = np.asarray(lsm) > 0.5
    dlat, dlon = np.diff(lat).mean(), np.diff(lon).mean()
    xs, ys = [], []
    for i in range(land.shape[0]):
        for j in range(land.shape[1]):
            if j + 1 < land.shape[1] and land[i, j] != land[i, j + 1]:
                x = lon[j] + dlon / 2
                xs += [x, x, None]; ys += [lat[i] - dlat / 2, lat[i] + dlat / 2, None]
            if i + 1 < land.shape[0] and land[i, j] != land[i + 1, j]:
                y = lat[i] + dlat / 2
                xs += [lon[j] - dlon / 2, lon[j] + dlon / 2, None]; ys += [y, y, None]
    return xs, ys


def _arrows(lat, lon, u, v, scale):
    """Arrow shafts + heads as one line trace (None-separated)."""
    xs, ys = [], []
    for i in range(0, len(lat), ARROW_EVERY):
        for j in range(0, len(lon), ARROW_EVERY):
            x0, y0 = lon[j], lat[i]
            dx, dy = u[i, j] * scale, v[i, j] * scale
            x1, y1 = x0 + dx, y0 + dy
            # two head barbs at +-150 degrees from the shaft, 30 % of its length
            for a in (2.6, -2.6):
                c, s = np.cos(a), np.sin(a)
                xs += [x1, x1 + 0.3 * (dx * c - dy * s), None]
                ys += [y1, y1 + 0.3 * (dx * s + dy * c), None]
            xs += [x0, x1, None]; ys += [y0, y1, None]
    return xs, ys


def rollout_figure(days, lat, lon, lsm, labels, height=760) -> go.Figure:
    """days: float32 [n, 6, H, W] (day 0 = the last observed day). labels: one string per day."""
    lat, lon = np.asarray(lat), np.asarray(lon)
    fig = make_subplots(rows=2, cols=3, subplot_titles=[f"{t} ({u})" for _, t, u, *_ in CHANNELS],
                        horizontal_spacing=0.07, vertical_spacing=0.08)
    cx, cy = coastline(lat, lon, lsm)
    shown = [[conv(d[k]) for k, (_, _, _, conv, *_) in enumerate(CHANNELS)] for d in days]
    ranges = []
    for k, (*_, centred) in enumerate(CHANNELS):
        stack = np.stack([s[k] for s in shown])
        lo, hi = float(np.nanmin(stack)), float(np.nanmax(stack))
        if centred:
            m = max(abs(lo), abs(hi), 1e-6); lo, hi = -m, m
        ranges.append((lo, hi))
    speed_max = max(float(np.nanmax(np.hypot(d[2], d[3]))) for d in days) or 1.0
    arrow_scale = ARROW_EVERY * abs(np.diff(lon).mean()) / speed_max

    def traces(n):
        out = []
        for k, (name, _, unit, _, cmap, _) in enumerate(CHANNELS):
            row, col = k // 3 + 1, k % 3 + 1
            lo, hi = ranges[k]
            xd, yd = fig.layout[f"xaxis{k + 1}"].domain, fig.layout[f"yaxis{k + 1}"].domain
            cb = dict(len=0.8 * (yd[1] - yd[0]), thickness=10, x=xd[1] + 0.004, xanchor="left",
                      y=(yd[0] + yd[1]) / 2, outlinewidth=0)
            out.append(go.Heatmap(z=shown[n][k], x=lon, y=lat, zmin=lo, zmax=hi, colorscale=cmap,
                                  colorbar=cb, hovertemplate=f"%{{y:.1f}}°N %{{x:.1f}}°E<br>%{{z:.1f}} {unit}<extra></extra>",
                                  xaxis=f"x{k + 1 if k else ''}", yaxis=f"y{k + 1 if k else ''}"))
        for k in (2, 3):  # wind arrows on both wind maps
            ax, ay = _arrows(lat, lon, days[n][2], days[n][3], arrow_scale)
            out.append(go.Scatter(x=ax, y=ay, mode="lines", line=dict(color="#1d1d1b", width=1),
                                  hoverinfo="skip", showlegend=False,
                                  xaxis=f"x{k + 1}", yaxis=f"y{k + 1}"))
        return out

    for t in traces(0):
        fig.add_trace(t)
    for k in range(6):  # static coastline, drawn once per panel, never animated
        fig.add_trace(go.Scatter(x=cx, y=cy, mode="lines", line=dict(color="#333", width=1),
                                 hoverinfo="skip", showlegend=False), row=k // 3 + 1, col=k % 3 + 1)
    moving = list(range(8))  # 6 heatmaps + 2 arrow layers; coastlines keep their indices 8..13
    fig.frames = [go.Frame(data=traces(n), traces=moving, name=str(n)) for n in range(len(days))]

    steps = [dict(method="animate", label=labels[n], args=[[str(n)], dict(mode="immediate",
                  frame=dict(duration=0, redraw=True), transition=dict(duration=0))]) for n in range(len(days))]
    fig.update_layout(
        height=height, margin=dict(l=10, r=40, t=40, b=70), plot_bgcolor="white", paper_bgcolor="white",
        font=dict(family="Inter, system-ui, sans-serif", size=12, color="#1d1d1b"),
        sliders=[dict(active=0, steps=steps, x=0.08, len=0.92, y=-0.07, currentvalue=dict(prefix="Day: "))],
        updatemenus=[dict(type="buttons", x=0, y=-0.07, xanchor="left", yanchor="top", showactive=False,
                          buttons=[dict(label="Play", method="animate",
                                        args=[None, dict(frame=dict(duration=700, redraw=True), fromcurrent=True)]),
                                   dict(label="Pause", method="animate",
                                        args=[[None], dict(mode="immediate", frame=dict(duration=0))])])],
    )
    for k in range(6):
        r, c = k // 3 + 1, k % 3 + 1
        fig.update_xaxes(showgrid=False, ticksuffix="°E", showticklabels=r == 2, row=r, col=c)
        fig.update_yaxes(showgrid=False, ticksuffix="°N", showticklabels=c == 1,
                         scaleanchor=f"x{k + 1 if k else ''}", row=r, col=c)
    return fig
