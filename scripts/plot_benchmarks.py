"""Render the public, anonymized timing summary as a README PNG."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter
import numpy as np


def plot_scaling(data: dict, output: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 6), facecolor='#f7f9fc')
    ax.set_facecolor('#f7f9fc')
    pages = [row['pages'] for row in data['documents']]
    for name, color, label, offset in [
        ('before', '#65758b', 'Before: one traversal per page', 12),
        ('after', '#e16c32', 'After: one traversal per document', -22),
    ]:
        values = [row[name]['median_ms'] for row in data['documents']]
        ax.plot(pages, values, marker='o', linewidth=2.5, markersize=7, color=color, label=label)
        for count, value in zip(pages, values, strict=True):
            ax.annotate(f'{value:.2f} ms', (count, value), xytext=(9, offset),
                        textcoords='offset points', fontsize=10, color=color)
    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.set_xlim(min(pages) / 1.7, max(pages) * 2.6)
    all_values = [row[name]['median_ms'] for row in data['documents'] for name in ('before', 'after')]
    ax.set_ylim(min(all_values) / 2.5, max(all_values) * 2.5)
    ax.set_xticks(pages, [f'{count:,}' for count in pages])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'))
    ax.grid(which='major', color='#dce3ed', linewidth=.8)
    ax.minorticks_off()
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xlabel('Synthetic PDF page count (log scale)', labelpad=12)
    ax.set_ylabel('Median milliseconds (log scale)', labelpad=12)
    ax.legend(loc='upper left', frameon=False, fontsize=10)
    fig.text(.09, .94, 'One document traversal scales better', fontsize=22, fontweight='bold', color='#12233d')
    subtitle = (f"{data['repeats']} runs after {data['warmups']} warmup"
                ' · One ASCII line per page · Identical output')
    fig.text(.09, .885, subtitle, fontsize=11, color='#52637b')
    largest = max(data['documents'], key=lambda row: row['pages'])
    fig.text(.09, .045, f"{largest['pages']:,} pages: {largest['speedup']:.1f}× faster."
             ' Generated fixtures only; this is not a production latency forecast.', fontsize=10, color='#52637b')
    fig.subplots_adjust(left=.12, right=.96, top=.82, bottom=.18)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=180, facecolor=fig.get_facecolor(), metadata={'Software': 'Matplotlib'})
    plt.close(fig)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=Path('benchmarks/summary.json'))
    parser.add_argument('--output', type=Path, default=Path('docs/assets/benchmark.png'))
    parser.add_argument('--comparison-data', type=Path, help='Optional before/after timings on the same local PDFs')
    parser.add_argument('--scaling-data', type=Path, help='Optional generated-PDF before/after timings')
    parser.add_argument('--scaling-output', type=Path, default=Path('docs/assets/scaling.png'))
    args = parser.parse_args()
    data = json.loads(args.data.read_text())
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 12})
    fig, ax = plt.subplots(figsize=(13, 8.5), facecolor='#f7f9fc')
    ax.set_facecolor('#f7f9fc')
    comparison = json.loads(args.comparison_data.read_text()) if args.comparison_data else None
    series = [
        ('pypdf', '#65758b', 'pypdf', [row['median_ms']['pypdf'] for row in data['documents']]),
        ('pdfium', '#1778b8', 'PDFium', [row['median_ms']['pdfium'] for row in data['documents']]),
    ]
    if comparison:
        if [(row['id'], row['pages']) for row in comparison['documents']] != [
            (row['id'], row['pages']) for row in data['documents']
        ]:
            raise ValueError('Before/after comparison does not match the plotted documents')
        for reference, row in zip(comparison['documents'], data['documents'], strict=True):
            if reference['engines']['rust']['after_ms'] != row['median_ms']['rust']:
                raise ValueError('Before/after comparison does not match the updated Rust timings')
        series.append(('rust_before', '#efb18a', 'Rust before patch',
                       [row['engines']['rust']['before_ms'] for row in comparison['documents']]))
    series.append(('rust', '#e16c32', 'Rust after patch' if comparison else 'Rust',
                   [row['median_ms']['rust'] for row in data['documents']]))
    y = np.arange(len(data['documents']))
    offsets = np.linspace(-.27, .27, len(series))
    for offset, (_, color, label, values) in zip(offsets, series, strict=True):
        ax.barh(y + offset, values, height=.145 if comparison else .20, color=color, label=label, zorder=3)
        for row, value in enumerate(values):
            label = f'{value:.3f} ms' if value < 1 else f'{value:.2f} ms'
            ax.text(value * 1.06, row + offset, label, va='center', fontsize=10, color='#223147')
    ax.set_yticks(y, [f"{row['id']}  |  {row['pages']} {'page' if row['pages'] == 1 else 'pages'}"
                      for row in data['documents']])
    ax.invert_yaxis()
    ax.set_xscale('log')
    ax.set_xlim(.25, 210)
    ticks = [.25, .5, 1, 2, 5, 10, 20, 50, 100, 200]
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f'{value:g}'))
    ax.minorticks_off()
    ax.grid(axis='x', which='major', color='#dce3ed', linewidth=.8, zorder=0)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(axis='both', length=0, pad=10, colors='#405169')
    ax.set_xlabel('Median milliseconds per complete PDF (log scale) — lower is better', labelpad=16, color='#405169')
    fig.text(.07, .945, 'Six private PDFs: local extraction timings',
             fontsize=23, fontweight='bold', color='#12233d')
    subtitle = (f"{data['repeats']} measured runs after {data['warmups']} warmups"
                " · Fresh parsing of in-memory bytes · Sequential worker")
    fig.text(.07, .902, subtitle, color='#52637b', fontsize=12)
    ax.legend(loc='lower left', bbox_to_anchor=(-.01, 1.025), ncol=len(series), frameon=False, fontsize=10)
    if comparison:
        before = sum(row['engines']['rust']['before_ms'] for row in comparison['documents'])
        after = sum(row['engines']['rust']['after_ms'] for row in comparison['documents'])
        note = (f'Rust patch: summed medians {before:.2f} → {after:.2f} ms'
                f' ({(1 - after / before) * 100:.1f}% lower). Small change; separate sequential runs.')
        fig.text(.07, .112, note, fontsize=10, color='#52637b')
    caveat = 'Speed does not establish text quality: the Rust prototype has Hebrew word-direction differences.'
    fig.text(.07, .075, caveat, fontsize=11, fontweight='bold', color='#9d4825')
    footer = (f"Python {data['python']} · {data['platform']} · pypdf {data['versions']['pypdf']}"
              f" · pypdfium2 {data['versions']['pdfium']} · {data['rust_engine']} · {data['date']}")
    fig.text(.07, .043, footer, fontsize=9, color='#62728a')
    fig.subplots_adjust(left=.17, right=.94, top=.80, bottom=.24 if comparison else .19)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=180, facecolor=fig.get_facecolor(), metadata={'Software': 'Matplotlib'})
    plt.close(fig)
    print(args.output)
    if args.scaling_data:
        plot_scaling(json.loads(args.scaling_data.read_text()), args.scaling_output)


if __name__ == '__main__':
    main()
