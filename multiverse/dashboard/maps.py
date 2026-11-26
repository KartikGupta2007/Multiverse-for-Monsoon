"""Plotly maps: all 6 channels for one run, or Prime / Multiverse / difference for one channel.
Both have a day slider and play button (animation frames), so scrubbing days never calls the server again."""
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# name, title, display unit, display = value * scale + offset (deltas use scale only), colour scale, centred on zero.
# Display units only; arrays stay physical (K, Pa) everywhere else.
CHANNELS = [
    ("t2m", "Temperature 2 m", "°C", 1.0, -273.15, "RdYlBu_r", False),
    ("tp", "Rain", "mm/day", 1.0, 0.0, "Blues", False),
    ("u10", "Wind east-west 10 m", "m/s", 1.0, 0.0, "RdBu_r", True),
    ("v10", "Wind north-south 10 m", "m/s", 1.0, 0.0, "RdBu_r", True),
    ("msl", "Sea-level pressure", "hPa", 0.01, 0.0, "Viridis", False),
    ("tcwv", "Water vapour column", "kg/m²", 1.0, 0.0, "YlGnBu", False),
]
WIND = (2, 3)
ARROW_EVERY = 2  # one wind arrow per 2 cells, so arrows stay readable on a 32 x 36 grid
INK = "#1d1d1b"


def show(a, k):
    return a * CHANNELS[k][3] + CHANNELS[k][4]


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


def arrows(lat, lon, u, v, scale):
    """Arrow shafts + heads as one None-separated line."""
    xs, ys = [], []
    for i in range(0, len(lat), ARROW_EVERY):
        for j in range(0, len(lon), ARROW_EVERY):
            x0, y0 = lon[j], lat[i]
            dx, dy = u[i, j] * scale, v[i, j] * scale
            x1, y1 = x0 + dx, y0 + dy
            for a in (2.6, -2.6):  # two head barbs at +-150 degrees from the shaft, 30 % of its length
                c, s = np.cos(a), np.sin(a)
                xs += [x1, x1 + 0.3 * (dx * c - dy * s), None]
                ys += [y1, y1 + 0.3 * (dx * s + dy * c), None]
            xs += [x0, x1, None]; ys += [y0, y1, None]
    return xs, ys


def _axis(n):
    return "" if n == 1 else str(n)


def _heat(fig, n, z, lat, lon, zr, cmap, unit):
    xd, yd = fig.layout[f"xaxis{n}"].domain, fig.layout[f"yaxis{n}"].domain
    cb = dict(len=0.8 * (yd[1] - yd[0]), thickness=10, x=xd[1] + 0.004, xanchor="left",
              y=(yd[0] + yd[1]) / 2, outlinewidth=0)
    return go.Heatmap(z=z, x=lon, y=lat, zmin=zr[0], zmax=zr[1], colorscale=cmap, colorbar=cb,
                      hovertemplate=f"%{{y:.1f}}°N %{{x:.1f}}°E<br>%{{z:.2f}} {unit}<extra></extra>",
                      xaxis=f"x{_axis(n)}", yaxis=f"y{_axis(n)}")


def _line(n, xs, ys, color=INK, width=1.0):
    return go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=color, width=width), hoverinfo="skip",
                      showlegend=False, xaxis=f"x{_axis(n)}", yaxis=f"y{_axis(n)}")


def _range(stack, centred):
    lo, hi = float(np.nanmin(stack)), float(np.nanmax(stack))
    if centred:
        m = max(abs(lo), abs(hi), 1e-6)
        return -m, m
    return lo, hi


def _arrow_scale(lon, *uv):
    """uv: [n, 2, H, W] (u, v) stacks; the fastest wind in any of them gets an arrow ARROW_EVERY cells long."""
    speed = max(float(np.nanmax(np.hypot(w[:, 0], w[:, 1]))) for w in uv) or 1.0
    return ARROW_EVERY * abs(np.diff(lon).mean()) / speed


def _finish(fig, frames, statics, labels, rows, cols, height):
    """Add the first frame + static layers, animation frames, slider, play button and axes."""
    for t in frames[0] + statics:
        fig.add_trace(t)
    moving = list(range(len(frames[0])))  # static layers come after the moving ones and keep their indices
    fig.frames = [go.Frame(data=tr, traces=moving, name=str(n)) for n, tr in enumerate(frames)]
    steps = [dict(method="animate", label=labels[n], args=[[str(n)], dict(mode="immediate",
                  frame=dict(duration=0, redraw=True), transition=dict(duration=0))]) for n in range(len(labels))]
    fig.update_layout(
        height=height, margin=dict(l=10, r=40, t=40, b=70), plot_bgcolor="white", paper_bgcolor="white",
        font=dict(family="Inter, system-ui, sans-serif", size=12, color=INK),
        sliders=[dict(active=0, steps=steps, x=0.08, len=0.92, y=-0.07, currentvalue=dict(prefix="Day: "))],
        updatemenus=[dict(type="buttons", x=0, y=-0.07, xanchor="left", yanchor="top", showactive=False,
                          buttons=[dict(label="Play", method="animate",
                                        args=[None, dict(frame=dict(duration=700, redraw=True), fromcurrent=True)]),
                                   dict(label="Pause", method="animate",
                                        args=[[None], dict(mode="immediate", frame=dict(duration=0))])])],
    )
    for n in range(1, rows * cols + 1):
        r, c = (n - 1) // cols + 1, (n - 1) % cols + 1
        fig.update_xaxes(showgrid=False, ticksuffix="°E", showticklabels=r == rows, row=r, col=c)
        fig.update_yaxes(showgrid=False, ticksuffix="°N", showticklabels=c == 1, scaleanchor=f"x{_axis(n)}",
                         row=r, col=c)
    return fig


def rollout_figure(days, lat, lon, lsm, labels, height=760) -> go.Figure:
    """All 6 channels of one run. days: float32 [n, 6, H, W] (day 0 = the last observed day)."""
    lat, lon = np.asarray(lat), np.asarray(lon)
    fig = make_subplots(rows=2, cols=3, subplot_titles=[f"{c[1]} ({c[2]})" for c in CHANNELS],
                        horizontal_spacing=0.07, vertical_spacing=0.08)
    ranges = [_range(show(days[:, k], k), CHANNELS[k][6]) for k in range(6)]
    sc = _arrow_scale(lon, days[:, 2:4])
    frames = []
    for d in days:
        tr = [_heat(fig, k + 1, show(d[k], k), lat, lon, ranges[k], CHANNELS[k][5], CHANNELS[k][2]) for k in range(6)]
        tr += [_line(k + 1, *arrows(lat, lon, d[2], d[3], sc)) for k in WIND]
        frames.append(tr)
    cx, cy = coastline(lat, lon, lsm)
    return _finish(fig, frames, [_line(k + 1, cx, cy, "#333") for k in range(6)], labels, 2, 3, height)


def pair_figure(a, b, lat, lon, lsm, labels, titles, unit, cmap, centred=False, wind=None, height=440) -> go.Figure:
    """a | b | b minus a. a, b: [n, H, W] in display units. wind: optional (wa, wb), each [n, 2, H, W] (u, v)."""
    lat, lon = np.asarray(lat), np.asarray(lon)
    fig = make_subplots(rows=1, cols=3, horizontal_spacing=0.07, subplot_titles=titles)
    zr = _range(np.concatenate([a, b]), centred)
    diff = b - a
    dr = _range(diff, True)
    sc = _arrow_scale(lon, *wind) if wind else 0.0
    frames = []
    for n in range(len(a)):
        tr = [_heat(fig, 1, a[n], lat, lon, zr, cmap, unit), _heat(fig, 2, b[n], lat, lon, zr, cmap, unit),
              _heat(fig, 3, diff[n], lat, lon, dr, "RdBu_r", unit)]
        if wind:
            tr += [_line(i + 1, *arrows(lat, lon, w[n, 0], w[n, 1], sc)) for i, w in enumerate(wind)]
        frames.append(tr)
    cx, cy = coastline(lat, lon, lsm)
    return _finish(fig, frames, [_line(n, cx, cy, "#333") for n in (1, 2, 3)], labels, 1, 3, height)


def compare_figure(prime, multi, k, lat, lon, lsm, labels, titles=None, height=440) -> go.Figure:
    """Channel k of two runs side by side plus their difference. prime, multi: float32 [n, 6, H, W]."""
    _, title, unit, scale, _, cmap, centred = CHANNELS[k]
    titles = titles or [f"Timeline Prime: {title} ({unit})", "Multiverse (shocked)", f"Multiverse minus Prime ({unit})"]
    wind = (prime[:, 2:4], multi[:, 2:4]) if k in WIND else None
    return pair_figure(show(prime[:, k], k), show(multi[:, k], k), lat, lon, lsm, labels, titles, unit, cmap,
                       centred, wind, height)


def pick_figure(field, lat, lon, lsm, centre, radius, height=380) -> go.Figure:
    """A clickable map for the custom shock centre: one near-invisible marker per cell carries the click."""
    lat, lon = np.asarray(lat), np.asarray(lon)
    fig = go.Figure(go.Heatmap(z=field, x=lon, y=lat, colorscale="Greys", showscale=False, opacity=0.35,
                               hoverinfo="skip"))
    gx, gy = np.meshgrid(lon, lat)
    fig.add_trace(go.Scatter(x=gx.ravel(), y=gy.ravel(), mode="markers", marker=dict(size=10, opacity=0.01),
                             hovertemplate="%{y:.1f}°N %{x:.1f}°E<extra>click: centre the shock here</extra>",
                             showlegend=False))
    cx, cy = coastline(lat, lon, lsm)
    fig.add_trace(go.Scatter(x=cx, y=cy, mode="lines", line=dict(color="#333", width=1), hoverinfo="skip",
                             showlegend=False))
    a = np.linspace(0, 2 * np.pi, 73)
    fig.add_trace(go.Scatter(x=centre[1] + radius * np.cos(a), y=centre[0] + radius * np.sin(a), mode="lines",
                             line=dict(color="#c73a1d", width=2), hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=[centre[1]], y=[centre[0]], mode="markers", hoverinfo="skip", showlegend=False,
                             marker=dict(symbol="cross-thin", size=16, line=dict(color="#c73a1d", width=2))))
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", dragmode=False)
    fig.update_xaxes(showgrid=False, ticksuffix="°E", range=[lon[0] - 0.5, lon[-1] + 0.5])
    fig.update_yaxes(showgrid=False, ticksuffix="°N", scaleanchor="x", range=[lat[0] - 0.5, lat[-1] + 0.5])
    return fig


def line_chart(x, series: dict, ytitle: str, height=240) -> go.Figure:
    colours = ["#0f7f8a", "#c73a1d", "#6b7f2a", "#7a5195", "#d08c00", "#3b5b92"]
    fig = go.Figure([go.Scatter(x=x, y=y, name=n, mode="lines+markers", line=dict(color=colours[i % 6]))
                     for i, (n, y) in enumerate(series.items())])
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", y=1.2), xaxis=dict(title="Day", dtick=1),
                      yaxis=dict(title=ytitle, rangemode="tozero", gridcolor="#eee"))
    return fig
