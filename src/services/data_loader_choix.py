import glob
import os
import re

import pandas as pd

from src.services.data_loader import MESES as MESES_CALZAPATO_KELDER

DATA_DIR_CHOIX = "data/raw/CHOIX"

# Choix lleva su propio calendario de meses disponibles: no siempre coincide
# con Calzapato/Kelder (ej. Choix ya tiene Noviembre cuando las otras dos
# unidades aún no lo suben), así que no se reutiliza MESES/MES_ORDEN tal cual.
MESES = MESES_CALZAPATO_KELDER + ["Noviembre"]
MES_ORDEN = {m: i for i, m in enumerate(MESES, start=1)}

COLUMNAS_ORIGEN = [
    "Sucursal", "Plaza", "Supervisor", "Meta Mensual",
    "Pares 2026", "Importe 2026", "Importe 2025", "Importe 2024",
]


def _resolver_archivo(mes: str, data_dir: str) -> str:
    """Los archivos vienen con prefijo numérico ('01 ENERO.xlsx') y sin acentos
    ('SEPTIEMBRE'), así que se busca ignorando el prefijo, mayúsculas y acentos."""
    coincidencias = glob.glob(os.path.join(data_dir, "*.xlsx"))
    objetivo = _normalizar(mes)
    for ruta in coincidencias:
        nombre = os.path.splitext(os.path.basename(ruta))[0]
        nombre_sin_prefijo = re.sub(r"^\d+\s*", "", nombre)
        if _normalizar(nombre_sin_prefijo) == objetivo:
            return ruta
    raise FileNotFoundError(f"No se encontró el archivo de {mes} en {data_dir}")


def _normalizar(texto: str) -> str:
    reemplazos = str.maketrans("ÁÉÍÓÚáéíóú", "AEIOUaeiou")
    return texto.translate(reemplazos).strip().lower()


def _leer_mes(mes: str, data_dir: str) -> pd.DataFrame:
    ruta = _resolver_archivo(mes, data_dir)
    # El nombre de la hoja de ventas varía entre archivos ("Ventas" o "Hoja1"),
    # así que se toma la primera hoja en vez de asumir un nombre fijo.
    primera_hoja = pd.ExcelFile(ruta).sheet_names[0]
    df = pd.read_excel(ruta, sheet_name=primera_hoja, header=1)
    df = df[COLUMNAS_ORIGEN].copy()
    df = df[df["Sucursal"].notna() & (df["Sucursal"] != "TOTALES")]

    for col in ["Meta Mensual", "Pares 2026", "Importe 2026", "Importe 2025", "Importe 2024"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # % recalculado localmente (no se usa el de la hoja, que trae texto
    # "Infinity%" cuando Meta Mensual es 0 — sucursal nueva sin meta asignada).
    df["Tiene Meta"] = df["Meta Mensual"] > 0
    df["% Alcance Meta"] = (
        df["Importe 2026"] / df["Meta Mensual"].replace(0, float("nan")) * 100
    )
    df["% Crecimiento vs 2025"] = _crecimiento_pct(df["Importe 2026"], df["Importe 2025"])
    df["% Crecimiento vs 2024"] = _crecimiento_pct(df["Importe 2026"], df["Importe 2024"])
    df["Ticket Promedio"] = (
        df["Importe 2026"] / df["Pares 2026"].replace(0, float("nan"))
    ).round(2)

    df.insert(0, "Mes", mes)
    df.insert(1, "Mes Orden", MES_ORDEN[mes])
    return df


def _crecimiento_pct(actual: pd.Series, anterior: pd.Series) -> pd.Series:
    """% de crecimiento vs un año base; NA cuando el año base fue 0 (sucursal
    no existía) — un crecimiento infinito no es una cifra financiera útil."""
    resultado = pd.Series(float("nan"), index=actual.index, dtype="float64")
    con_base = anterior > 0
    resultado[con_base] = ((actual[con_base] - anterior[con_base]) / anterior[con_base] * 100).round(2)
    return resultado


def cargar_todos_los_meses(data_dir: str = DATA_DIR_CHOIX) -> pd.DataFrame:
    frames = [_leer_mes(mes, data_dir) for mes in MESES]
    return pd.concat(frames, ignore_index=True).sort_values(["Mes Orden", "Sucursal"])


def clasificar_sucursales(df: pd.DataFrame) -> pd.DataFrame:
    """Clasificación por cuartiles de % de alcance de meta promedio (mismo
    método que en Calzapato/Kelder, por consistencia): cuartiles relativos
    al propio conjunto de sucursales, no un umbral fijo tipo '100% = cumple',
    porque NINGUNA sucursal se acerca al 100% en ningún mes del periodo —
    un umbral fijo dejaría a todas en el peor nivel sin poder discriminar.
    Las sucursales sin meta asignada ese mes (recién abiertas) se excluyen
    del promedio de alcance, no se cuentan como 0%.
    """
    con_meta = df[df["Tiene Meta"]]
    resumen = (
        con_meta.groupby("Sucursal")
        .agg(
            Promedio_Alcance=("% Alcance Meta", "mean"),
            Importe_Total_2026=("Importe 2026", "sum"),
            Importe_Total_2025=("Importe 2025", "sum"),
            Pares_Total=("Pares 2026", "sum"),
            Meses_Con_Meta=("Mes", "count"),
        )
        .reset_index()
    )
    resumen["Sucursal Nueva (sin 2025)"] = resumen["Importe_Total_2025"] == 0
    resumen["% Crecimiento Acumulado vs 2025"] = _crecimiento_pct(
        resumen["Importe_Total_2026"], resumen["Importe_Total_2025"]
    )
    resumen["Ticket Promedio"] = (
        resumen["Importe_Total_2026"] / resumen["Pares_Total"].replace(0, float("nan"))
    ).round(2)

    percentil = resumen["Promedio_Alcance"].rank(pct=True, method="first")

    def categoria(p: float) -> str:
        if p <= 0.25:
            return "Crítico"
        if p <= 0.5:
            return "Bajo"
        if p <= 0.75:
            return "Aceptable"
        return "Sobresaliente"

    resumen["Categoría"] = percentil.apply(categoria)

    tendencia = _tendencia_por_sucursal(con_meta)
    resumen = resumen.merge(tendencia, on="Sucursal", how="left")
    resumen["Tendencia"] = resumen["Tendencia"].fillna("⚠️ Datos insuficientes")

    return resumen.sort_values("Promedio_Alcance")


def _tendencia_por_sucursal(df: pd.DataFrame) -> pd.DataFrame:
    """Mismo enfoque que en Calzapato/Kelder: trimestre más reciente vs el
    inmediato anterior, sobre % Alcance Meta en vez de estrellas."""
    meses_presentes = sorted(df["Mes"].unique(), key=MES_ORDEN.get)
    trimestre_anterior = meses_presentes[-6:-3]
    trimestre_reciente = meses_presentes[-3:]

    prom_inicio = df[df["Mes"].isin(trimestre_anterior)].groupby("Sucursal")["% Alcance Meta"].mean()
    prom_fin = df[df["Mes"].isin(trimestre_reciente)].groupby("Sucursal")["% Alcance Meta"].mean()

    todas_sucursales = df["Sucursal"].unique()
    prom_inicio = prom_inicio.reindex(todas_sucursales)
    prom_fin = prom_fin.reindex(todas_sucursales)
    diferencia = (prom_fin - prom_inicio)

    def etiqueta(sucursal: str) -> str:
        if pd.isna(prom_fin[sucursal]):
            return "⚠️ Sin datos recientes"
        if pd.isna(prom_inicio[sucursal]):
            return "🆕 Sucursal nueva"
        d = diferencia[sucursal]
        if d >= 10:
            return "📈 Mejorando"
        if d <= -10:
            return "📉 Empeorando"
        return "➡️ Estable"

    tendencia = pd.Series(todas_sucursales, index=todas_sucursales).apply(etiqueta).rename("Tendencia")
    tendencia.index.name = "Sucursal"
    return tendencia.reset_index()


if __name__ == "__main__":
    import sys, io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    df = cargar_todos_los_meses()
    print(df.shape)
    print(df["Mes"].value_counts())
    c = clasificar_sucursales(df)
    print(c["Categoría"].value_counts())
    print(c.sort_values("Promedio_Alcance").to_string())
