import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from src.services.data_loader_choix import cargar_todos_los_meses, clasificar_sucursales

COLOR_SURFACE = "#fcfcfb"
COLOR_TEXT_PRIMARY = "#0b0b0b"
COLOR_TEXT_SECONDARY = "#52514e"
COLOR_MUTED = "#898781"
COLOR_GRID = "#e1e0d9"

COLOR_CATEGORIA = {
    "Sobresaliente": "#0ca30c",
    "Aceptable": "#8fbf3f",
    "Bajo": "#fab219",
    "Crítico": "#d03b3b",
}
TENDENCIA_COLORES = {
    "Empeorando": "#fdecec", "Estable": "#fff6e0", "Mejorando": "#eaf7ea",
    "Sin datos recientes": "#ececec", "Sucursal nueva": "#e8f0fd",
    "Datos insuficientes": "#ececec",
}


def generar_reporte(data_dir: str = None, salida: str = "reports/reporte_ejecutivo_choix.png") -> str:
    df = cargar_todos_los_meses(data_dir) if data_dir else cargar_todos_los_meses()
    clasif = clasificar_sucursales(df)
    criticas = clasif[clasif["Categoría"] == "Crítico"].sort_values("Promedio_Alcance")

    fig = plt.figure(figsize=(15, 17), facecolor=COLOR_SURFACE)
    gs = fig.add_gridspec(
        4, 1, height_ratios=[1.3, 2.4, 3.8, 0.7], hspace=0.42, top=0.91, bottom=0.02, left=0.06, right=0.96,
    )

    _seccion_titulo(fig, df, clasif)
    _seccion_kpis(fig.add_subplot(gs[0]), df, clasif)
    _seccion_evolucion(fig.add_subplot(gs[1]), df)
    _seccion_tabla(fig.add_subplot(gs[2]), clasif)
    _seccion_conclusion(fig.add_subplot(gs[3]), df, clasif, criticas)

    fig.savefig(salida, dpi=170, facecolor=COLOR_SURFACE, bbox_inches="tight")
    plt.close(fig)
    return salida


def _seccion_titulo(fig, df, clasif):
    meses_presentes = df.sort_values("Mes Orden")["Mes"].unique()
    periodo = f"{meses_presentes[0]} – {meses_presentes[-1]} 2026"
    total_sucursales = df["Sucursal"].nunique()
    sin_meta = total_sucursales - len(clasif)
    nota_sin_meta = f" (+{sin_meta} sin meta asignada aún)" if sin_meta else ""

    fig.text(
        0.06, 0.985,
        "Reporte Ejecutivo Financiero — Choix",
        fontsize=24, fontweight="bold", color=COLOR_TEXT_PRIMARY, ha="left", va="top",
    )
    fig.text(
        0.06, 0.963,
        f"Periodo: {periodo}  ·  {len(clasif)} sucursales evaluadas{nota_sin_meta}  ·  Ventas vs Meta y comparativo interanual",
        fontsize=13, color=COLOR_TEXT_SECONDARY, ha="left", va="top",
    )


def _seccion_kpis(ax, df, clasif):
    ax.axis("off")
    importe_total = df["Importe 2026"].sum()
    meta_total = df["Meta Mensual"].sum()
    alcance_global = importe_total / meta_total * 100
    importe_2025 = df["Importe 2025"].sum()
    crecimiento_global = (importe_total - importe_2025) / importe_2025 * 100
    n_critico = (clasif["Categoría"] == "Crítico").sum()

    tarjetas = [
        ("Ventas acumuladas\n(9 meses)", f"${importe_total/1e6:.1f}M", COLOR_TEXT_PRIMARY),
        ("Alcance de meta\nglobal (ponderado)", f"{alcance_global:.1f}%", COLOR_CATEGORIA["Crítico"]),
        ("Crecimiento vs\nmismo periodo 2025", f"{crecimiento_global:+.1f}%", COLOR_CATEGORIA["Sobresaliente"]),
        ("Sucursales en\nnivel Crítico", f"{n_critico}", COLOR_CATEGORIA["Crítico"]),
    ]

    ancho = 1.0 / len(tarjetas)
    for i, (etiqueta, valor, color) in enumerate(tarjetas):
        x0 = i * ancho + 0.01
        box = FancyBboxPatch(
            (x0, 0.05), ancho - 0.02, 0.9,
            boxstyle="round,pad=0.01,rounding_size=0.02",
            linewidth=1.2, edgecolor=COLOR_GRID, facecolor="white",
            transform=ax.transAxes, clip_on=False,
        )
        ax.add_patch(box)
        ax.text(x0 + (ancho - 0.02) / 2, 0.62, valor, transform=ax.transAxes,
                ha="center", va="center", fontsize=22, fontweight="bold", color=color)
        ax.text(x0 + (ancho - 0.02) / 2, 0.2, etiqueta, transform=ax.transAxes,
                ha="center", va="center", fontsize=10.5, color=COLOR_TEXT_SECONDARY)


def _seccion_evolucion(ax, df):
    mensual = (
        df.groupby(["Mes Orden", "Mes"])
        .agg(Meta=("Meta Mensual", "sum"), Importe=("Importe 2026", "sum"))
        .reset_index().sort_values("Mes Orden")
    )
    mensual["Alcance"] = mensual["Importe"] / mensual["Meta"] * 100

    ax.plot(mensual["Mes"], mensual["Alcance"], color="#2a78d6", linewidth=2.5,
            marker="o", markersize=8, markerfacecolor="white", markeredgewidth=2, markeredgecolor="#2a78d6")
    ax.axhline(100, color=COLOR_MUTED, linewidth=1.2, linestyle="--")
    ax.text(mensual["Mes"].iloc[-1], 103, "Meta (100%)", ha="right", fontsize=9.5, color=COLOR_MUTED)

    for _, row in mensual.iterrows():
        ax.annotate(f"{row['Alcance']:.0f}%", (row["Mes"], row["Alcance"]),
                    textcoords="offset points", xytext=(0, 12), ha="center", fontsize=10, color=COLOR_TEXT_PRIMARY)

    ax.set_title("Alcance de meta mensual consolidado (Importe real ÷ Meta) — nunca se ha llegado al 100%",
                 fontsize=14.5, fontweight="bold", color=COLOR_TEXT_PRIMARY, loc="left", pad=14)
    ax.set_ylim(0, 115)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(COLOR_MUTED)
    ax.tick_params(colors=COLOR_TEXT_SECONDARY, labelsize=11)
    ax.yaxis.grid(True, color=COLOR_GRID, linewidth=1)
    ax.set_axisbelow(True)


def _seccion_tabla(ax, clasif):
    ax.axis("off")
    ax.set_title(
        f"Las {len(clasif)} sucursales — ranking por % de alcance de meta promedio",
        fontsize=14.5, fontweight="bold", color=COLOR_TEXT_PRIMARY, loc="left", pad=14,
    )

    columnas = ["Sucursal", "Alcance\nmeta", "Categoría", "Tendencia", "Crec. vs 2025", "Ticket prom."]
    filas = []
    for _, row in clasif.iterrows():
        crecimiento = row["% Crecimiento Acumulado vs 2025"]
        crec_texto = "Nueva" if row["Sucursal Nueva (sin 2025)"] else (
            f"{crecimiento:+.0f}%" if pd_notna(crecimiento) else "N/D"
        )
        tendencia_texto = (
            row["Tendencia"].replace("📉 ", "").replace("📈 ", "").replace("➡️ ", "")
            .replace("⚠️ ", "").replace("🆕 ", "")
        )
        filas.append([
            row["Sucursal"], f"{row['Promedio_Alcance']:.0f}%", row["Categoría"],
            tendencia_texto, crec_texto, f"${row['Ticket Promedio']:.0f}",
        ])

    tabla = ax.table(cellText=filas, colLabels=columnas, cellLoc="left", loc="upper left",
                      colWidths=[0.34, 0.11, 0.16, 0.17, 0.13, 0.12], bbox=[0, 0, 1, 0.93])
    tabla.auto_set_font_size(False)
    tabla.set_fontsize(9.5)
    tabla.scale(1, 1.5)

    for (r, c), cell in tabla.get_celld().items():
        cell.set_edgecolor(COLOR_GRID)
        if r == 0:
            cell.set_facecolor("#f0efec")
            cell.set_text_props(fontweight="bold", color=COLOR_TEXT_PRIMARY)
        else:
            cell.set_facecolor("white")
            cell.set_text_props(color=COLOR_TEXT_PRIMARY)
            if c == 2:
                cat = filas[r - 1][2]
                cell.set_text_props(color=COLOR_CATEGORIA.get(cat, COLOR_TEXT_PRIMARY), fontweight="bold")
            if c == 3:
                cell.set_facecolor(TENDENCIA_COLORES.get(filas[r - 1][3], "white"))


def _seccion_conclusion(ax, df, clasif, criticas):
    ax.axis("off")
    importe_total = df["Importe 2026"].sum()
    meta_total = df["Meta Mensual"].sum()
    alcance_global = importe_total / meta_total * 100
    nuevas = clasif["Sucursal Nueva (sin 2025)"].sum()

    texto = (
        f"⚠ Hallazgo principal: el alcance de meta global del periodo es de {alcance_global:.0f}% — "
        f"ningún mes individual ha alcanzado el 100% de la meta. {len(criticas)} sucursales están en nivel "
        f"Crítico (cuartil más bajo de alcance). {nuevas} sucursales son de apertura reciente y no cuentan "
        "con histórico 2025 para comparar crecimiento. Se recomienda revisar el proceso de fijación de metas "
        "(el monto mensual varía fuertemente mes a mes) y priorizar intervención en las sucursales críticas."
    )

    box = FancyBboxPatch(
        (0, 0.05), 1, 0.88,
        boxstyle="round,pad=0.01,rounding_size=0.02",
        linewidth=1, edgecolor=COLOR_CATEGORIA["Crítico"], facecolor="#fdecec",
        transform=ax.transAxes, clip_on=False,
    )
    ax.add_patch(box)
    ax.text(
        0.015, 0.47, texto,
        transform=ax.transAxes, ha="left", va="center", fontsize=10.8,
        color=COLOR_TEXT_PRIMARY, wrap=True,
    )


def pd_notna(valor) -> bool:
    import pandas as pd
    return pd.notna(valor)


if __name__ == "__main__":
    ruta = generar_reporte()
    print(f"Reporte generado en: {ruta}")
