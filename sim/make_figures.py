"""
Generate the figures and the animated GIF used in the README.

    python3 sim/make_figures.py

Writes into images/.
"""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle

sys.path.insert(0, str(Path(__file__).resolve().parent))
from firefly_sim import ring_coupling, simulate  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "images"
OUT.mkdir(exist_ok=True)

BG = "#0d1117"
FG = "#c9d1d9"
GLOW = "#ffd166"
ACCENT = "#58a6ff"
DIM = "#21262d"

N = 20
RING_K = 2              # each unit sees 2 neighbours each way, as it would
                        # with the radio turned down. All-to-all coupling
                        # locks in under a second, which makes a dull film.
EPSILON = 0.05
SWITCH_MS = 8_000.0     # coupling comes on here - this is button B
DURATION_MS = 20_000.0
SEED = 7

plt.rcParams.update(
    {
        "figure.facecolor": BG,
        "axes.facecolor": BG,
        "savefig.facecolor": BG,
        "text.color": FG,
        "axes.labelcolor": FG,
        "xtick.color": FG,
        "ytick.color": FG,
        "axes.edgecolor": "#30363d",
        "font.size": 10,
    }
)

COUPLING = ring_coupling(N, RING_K)


def demo_run():
    return simulate(
        n=N,
        epsilon=EPSILON,
        coupling=COUPLING,
        coupling_on_at_ms=SWITCH_MS,
        duration_ms=DURATION_MS,
        seed=SEED,
    )


def raster_figure(run):
    """Flash times. The whole project in one picture."""
    control = simulate(
        n=N,
        epsilon=0.0,
        coupling=COUPLING,
        duration_ms=DURATION_MS,
        seed=SEED,
    )

    fig, axes = plt.subplots(2, 1, figsize=(10, 5.5), sharex=True)
    for ax, r, title in (
        (axes[0], control, "Control - coupling never switched on"),
        (axes[1], run, "Coupling switched on at 8 s"),
    ):
        if r.flashes:
            t, u = zip(*r.flashes)
            ax.scatter(
                np.array(t) / 1000.0, u, s=7, c=GLOW, marker="|", linewidths=1.6
            )
        ax.set_title(title, loc="left", fontsize=11, color=FG, pad=8)
        ax.set_ylabel("micro:bit")
        ax.set_ylim(-1, N)
        ax.grid(alpha=0.12, color=FG)

    axes[1].axvline(SWITCH_MS / 1000.0, color=ACCENT, lw=1.4, ls="--", alpha=0.9)
    axes[1].text(
        SWITCH_MS / 1000.0 + 0.25, N - 2.2, "coupling on", color=ACCENT, fontsize=9
    )
    axes[1].set_xlabel("seconds")
    fig.suptitle(
        f"{N} pulse-coupled oscillators, each seeing {RING_K} neighbours either side",
        color=FG,
        fontsize=13,
        y=0.98,
    )
    fig.tight_layout()
    fig.savefig(OUT / "raster.png", dpi=160)
    plt.close(fig)


def order_figure():
    """How fast it locks, as a function of coupling strength."""
    fig, ax = plt.subplots(figsize=(10, 3.6))
    for eps, colour in zip(
        [0.0, 0.02, 0.05, 0.15], ["#6e7681", "#a371f7", ACCENT, GLOW]
    ):
        r = simulate(
            n=N,
            epsilon=eps,
            coupling=COUPLING,
            coupling_on_at_ms=SWITCH_MS,
            duration_ms=DURATION_MS,
            seed=SEED,
        )
        ax.plot(r.times / 1000.0, r.order, color=colour, lw=1.8, label=f"epsilon = {eps}")

    ax.axvline(SWITCH_MS / 1000.0, color=FG, lw=1.2, ls="--", alpha=0.4)
    ax.axhline(0.95, color=FG, ls=":", lw=1, alpha=0.5)
    ax.text(0.2, 0.965, "synchronised", fontsize=8, color=FG, alpha=0.7)
    ax.set_xlabel("seconds")
    ax.set_ylabel("order parameter")
    ax.set_ylim(0, 1.05)
    ax.grid(alpha=0.12, color=FG)
    ax.legend(facecolor=BG, edgecolor="#30363d", labelcolor=FG, fontsize=9, loc="lower right")
    ax.set_title(
        "Stronger coupling locks faster. Zero coupling never locks.",
        loc="left",
        fontsize=11,
        pad=8,
    )
    fig.tight_layout()
    fig.savefig(OUT / "order.png", dpi=160)
    plt.close(fig)


def gif(run, path, frame_every=5, tau_ms=220.0, colours=64):
    """Ring of fireflies glowing and settling into unison."""
    from PIL import Image

    n = run.n
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False) - np.pi / 2
    xs, ys = np.cos(angles), np.sin(angles)

    dt = run.times[1] - run.times[0]
    last_flash = np.full(n, -1e9)
    flash_lookup = {}
    for t, u in run.flashes:
        flash_lookup.setdefault(int(t), []).append(u)

    frames = []
    fig = plt.figure(figsize=(4.4, 4.8), dpi=90)

    for step in range(0, len(run.times), frame_every):
        now = run.times[step]
        for t in range(int(now - dt * frame_every) + 1, int(now) + 1):
            for u in flash_lookup.get(t, []):
                last_flash[u] = t

        glow = np.clip(np.exp(-(now - last_flash) / tau_ms), 0.0, 1.0)

        fig.clf()
        ax = fig.add_axes([0.02, 0.10, 0.96, 0.80])
        ax.set_xlim(-1.35, 1.35)
        ax.set_ylim(-1.35, 1.35)
        ax.set_aspect("equal")
        ax.axis("off")

        for i in range(n):
            g = glow[i]
            if g > 0.02:
                ax.add_patch(
                    Circle((xs[i], ys[i]), 0.10 + 0.16 * g, color=GLOW, alpha=0.16 * g)
                )
            ax.add_patch(
                Circle(
                    (xs[i], ys[i]),
                    0.072,
                    facecolor=(
                        (1.0, 0.82 + 0.18 * g, 0.40 + 0.55 * g) if g > 0.02 else DIM
                    ),
                    edgecolor="#30363d",
                    lw=0.8,
                    alpha=0.35 + 0.65 * g if g > 0.02 else 1.0,
                )
            )

        r = run.order[step]
        bar = fig.add_axes([0.14, 0.045, 0.72, 0.022])
        bar.set_xlim(0, 1)
        bar.set_ylim(0, 1)
        bar.axis("off")
        bar.add_patch(plt.Rectangle((0, 0), 1, 1, color=DIM))
        bar.add_patch(plt.Rectangle((0, 0), r, 1, color=ACCENT if r < 0.95 else GLOW))

        label = "independent" if now < SWITCH_MS else "coupled"
        fig.text(
            0.5,
            0.945,
            f"{now / 1000:4.1f}s  {label:>11}  sync {r:.2f}",
            ha="center",
            color=FG if now < SWITCH_MS else GLOW,
            fontsize=10,
            family="monospace",
        )

        fig.canvas.draw()
        buf = np.asarray(fig.canvas.buffer_rgba())[:, :, :3]
        frames.append(
            Image.fromarray(buf.copy()).quantize(colors=colours, method=Image.MEDIANCUT)
        )

    plt.close(fig)
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=100,
        loop=0,
        optimize=True,
    )
    return len(frames)


if __name__ == "__main__":
    run = demo_run()

    raster_figure(run)
    print("wrote images/raster.png")

    order_figure()
    print("wrote images/order.png")

    n_frames = gif(run, OUT / "firefly.gif")
    size_mb = (OUT / "firefly.gif").stat().st_size / 1e6
    print(f"wrote images/firefly.gif ({n_frames} frames, {size_mb:.1f} MB)")

    t = run.sync_time_ms()
    if t is None:
        print("\nnever synchronised")
    else:
        print(f"\nsynchronised {(t - SWITCH_MS) / 1000:.1f} s after coupling switched on")
