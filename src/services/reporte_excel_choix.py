import pandas as pd

from src.services.data_loader_choix import cargar_todos_los_meses, clasificar_sucursales
from src.services.data_loader import MESES

COLOR_CATEGORIA = {
    "Sobresaliente": "C6EFCE",
    "Aceptable": "E2EFDA",
    "Bajo": "FFEB9C",
    "Crítico": "FFC7CE",
}


def generar_excel(salida: str = "reports/Analisis_Financiero_Choix.xlsx") -> str:
    df = cargar_todos_los_meses()
    clasif = clasificar_sucursales(df)
    criticas = clasif[clasif["Categoría"] == "Crítico"].sort_values("Promedio_Alcance")

    meses_presentes = df.sort_values("Mes Orden")["Mes"].unique()
    periodo = f"{meses_presentes[0]} - {meses_presentes[-1]} 2026"
    importe_total = df["Importe 2026"].sum()
    meta_total = df["Meta Mensual"].sum()
    importe_2025 = df["Importe 2025"].sum()

    resumen_general = pd.DataFrame({
        "Indicador": [
            "Sucursales evaluadas",
            "Sucursales sin meta asignada aún",
            "Periodo",
            "Ventas acumuladas (Importe 2026)",
            "Meta acumulada del periodo",
            "% Alcance de meta global (ponderado)",
            "Ventas mismo periodo 2025",
            "% Crecimiento vs 2025",
            "Sucursales en nivel Crítico",
            "Mejor sucursal (alcance)",
            "Peor sucursal (alcance)",
        ],
        "Valor": [
            len(clasif),
            df["Sucursal"].nunique() - len(clasif),
            periodo,
            round(importe_total, 2),
            round(meta_total, 2),
            round(importe_total / meta_total * 100, 1),
            round(importe_2025, 2),
            round((importe_total - importe_2025) / importe_2025 * 100, 1),
            len(criticas),
            clasif.sort_values("Promedio_Alcance", ascending=False).iloc[0]["Sucursal"],
            clasif.sort_values("Promedio_Alcance").iloc[0]["Sucursal"],
        ],
    })

    evolucion_mensual = df.pivot_table(index="Sucursal", columns="Mes", values="% Alcance Meta")
    evolucion_mensual = evolucion_mensual[[m for m in MESES if m in evolucion_mensual.columns]].round(1)

    criticas_detalle = criticas.merge(
        evolucion_mensual, left_on="Sucursal", right_index=True
    )

    clasif_export = clasif.sort_values(["Categoría", "Promedio_Alcance"])

    with pd.ExcelWriter(salida, engine="openpyxl") as writer:
        resumen_general.to_excel(writer, sheet_name="Resumen Ejecutivo", index=False)
        criticas_detalle.to_excel(writer, sheet_name="Sucursales Criticas", index=False)
        clasif_export.to_excel(writer, sheet_name="Ranking Completo", index=False)
        df.to_excel(writer, sheet_name="Datos Detalle", index=False)

        _formatear(writer, "Resumen Ejecutivo", resumen_general)
        _formatear(writer, "Sucursales Criticas", criticas_detalle)
        _formatear(writer, "Ranking Completo", clasif_export, colorear_categoria=True)
        _formatear(writer, "Datos Detalle", df)

    return salida


def _formatear(writer, hoja, df, colorear_categoria=False):
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    ws = writer.sheets[hoja]
    header_fill = PatternFill("solid", fgColor="2A78D6")
    header_font = Font(color="FFFFFF", bold=True)

    for col_idx in range(1, len(df.columns) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for col_idx, col in enumerate(df.columns, start=1):
        max_len = max(len(str(col)), df[col].apply(lambda v: len(str(v))).max() if len(df) else 0)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 45)

    ws.freeze_panes = "A2"

    if colorear_categoria and "Categoría" in df.columns:
        col_idx = df.columns.get_loc("Categoría") + 1
        for row_idx, valor in enumerate(df["Categoría"], start=2):
            color = COLOR_CATEGORIA.get(valor)
            if color:
                ws.cell(row=row_idx, column=col_idx).fill = PatternFill("solid", fgColor=color)


if __name__ == "__main__":
    ruta = generar_excel()
    print(f"Excel generado en: {ruta}")
