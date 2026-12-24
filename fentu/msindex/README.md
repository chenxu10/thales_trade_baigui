# Mises Stationarity Index

`MS_Index_Max_Quartiles.xlsx` contains the annual MS index data from
[msindex.net](https://msindex.net/) plus a `Scaled MS Index` column.

The raw MS index is:

```
M_t = equity_t / netWorth_t
```

The scaled series uses the running geometric mean, including the current
observation:

```
G_t = (M_1 * M_2 * ... * M_t) ** (1 / t)
Scaled_t = M_t / G_t
```

Generate the chart:

```bash
uv run python -m fentu.msindex.plot_ms_index
```

This writes `figures/ms_index_max_quartiles.png`. Use `--help` for alternate
workbook/output paths.
