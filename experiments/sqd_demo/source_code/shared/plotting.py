from pathlib import Path
import matplotlib.pyplot as plt

def line_plot(records, x, y, xlabel, ylabel, path):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    plt.figure(); plt.plot([r[x] for r in records], [r[y] for r in records], marker="o")
    plt.xlabel(xlabel); plt.ylabel(ylabel); plt.grid(True, alpha=.3); plt.tight_layout(); plt.savefig(path); plt.close()
