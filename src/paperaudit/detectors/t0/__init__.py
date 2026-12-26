"""T0 detectors: run on every paper (design.md §4 M5).

Implemented: range.metric_domain, recompute.derived, recompute.change_columns, pattern.formula_fit, stats.constraints, dup.table_rows,
             pattern.sequence, pattern.grid,
             dup.curves_intra, physics.bounds, dup.images_intra
Planned:     consistency.text_vs_tables,
             provenance.baseline_tagging,
             meta.publication_status
"""

from . import (  # noqa: F401
    benchmarks,  # baseline tagging, metric ontology, …: registered only when imported
    change_columns,
    confusion,
    derived,
    dup_curves,
    dup_images,
    dup_rows,
    f1,
    formula_fit,
    metric_domain,
    patterns,
    physics,
    rank_percent,
    run_stats,
    stats_constraints,
    units,
)
