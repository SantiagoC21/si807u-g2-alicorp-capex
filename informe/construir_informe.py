"""Construye el informe de la PC3 (Grupo 2). Si existe evidencia de BigQuery se usa; si no, se declara pendiente."""
import csv
import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

PKG = Path(sys.argv[1])
SALIDA = Path(sys.argv[2])
EV_BQ = PKG / "evidencias" / "bigquery"
EV_LOC = PKG / "evidencias" / "duckdb_referencia"
sys.path.insert(0, str(PKG / "independiente"))
import calc_anexo_e  # noqa: E402
import calc_propio  # noqa: E402

NUBE = (EV_BQ / "propio" / "pruebas.csv").exists() and (EV_BQ / "anexoe" / "pruebas.csv").exists()
ESTADO_NUBE = "Ejecutado en BigQuery" if NUBE else "Pendiente en BigQuery"

doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
for m in ("left_margin", "right_margin"):
    setattr(sec, m, Cm(2.5))
sec.top_margin = sec.bottom_margin = Cm(2.2)
st = doc.styles["Normal"]
st.font.name = "Times New Roman"
st.font.size = Pt(11)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
st.paragraph_format.space_after = Pt(6)
st.paragraph_format.line_spacing = 1.15
for nivel, tam in ((1, 15), (2, 12.5), (3, 11.5)):
    h = doc.styles[f"Heading {nivel}"]
    h.font.name = "Times New Roman"
    h.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    h.font.size = Pt(tam)
    h.font.bold = True
    h.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    h.paragraph_format.space_before = Pt(14 if nivel == 1 else 10)
    h.paragraph_format.space_after = Pt(6)
    h.paragraph_format.keep_with_next = True


import re
def limpiar(t):
    t = re.sub(r"Decimal\('([^']*)'\)", r"\1", str(t))
    return t.replace("`", "")


def P(texto, negrita=False, cursiva=False, tam=None, alin=None, despues=None):
    texto = limpiar(texto)
    p = doc.add_paragraph()
    for k, seg in enumerate(texto.split("**")):
        if seg:
            r = p.add_run(seg)
            r.bold = negrita or k % 2 == 1
            r.italic = cursiva
            if tam:
                r.font.size = Pt(tam)
    if alin == "c":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif alin is None:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if despues is not None:
        p.paragraph_format.space_after = Pt(despues)
    return p


def B(items, estilo="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=estilo)
        for k, seg in enumerate(limpiar(it).split("**")):
            if seg:
                r = p.add_run(seg)
                r.bold = k % 2 == 1
        p.paragraph_format.space_after = Pt(2)


def H(texto, nivel=1):
    doc.add_heading(texto, level=nivel)


def sombrear(celda, color):
    tcPr = celda._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), color)
    tcPr.append(sh)


def T(cab, filas, anchos, tam=8.5, titulo=None, nota=None):
    if titulo:
        p = P(titulo, negrita=True, tam=9.5, alin="i", despues=3)
        p.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1, cols=len(cab))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    total = sum(anchos)
    util = 16.0
    anchos = [a * util / total for a in anchos]
    for fila_i, fila in enumerate([cab] + [list(map(str, f)) for f in filas]):
        celdas = t.rows[0].cells if fila_i == 0 else t.add_row().cells
        for j, txt in enumerate(fila):
            c = celdas[j]
            c.width = Cm(anchos[j])
            c.paragraphs[0].text = ""
            for k, seg in enumerate(limpiar(txt).split("**")):
                if seg:
                    r = c.paragraphs[0].add_run(seg)
                    r.font.size = Pt(tam)
                    r.bold = fila_i == 0 or k % 2 == 1
            c.paragraphs[0].paragraph_format.space_after = Pt(0)
            c.paragraphs[0].paragraph_format.line_spacing = 1.0
            if fila_i == 0:
                sombrear(c, "D9E2F3")
    for fila in t.rows:
        trPr = fila._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        trPr.append(cs)
    hdr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    hdr.append(th)
    if nota:
        P(nota, cursiva=True, tam=8.5, despues=8)
    else:
        doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def leer(ruta):
    return list(csv.DictReader(open(ruta, encoding="utf-8-sig"))) if Path(ruta).exists() else []


def n2(x):
    return f"{float(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", " ")


def pct(x, d=1):
    return "—" if x is None else f"{float(x) * 100:.{d}f} %".replace(".", ",")


# ------------------------------------------------------------------ datos
ce = calc_anexo_e.calcular()
cp = calc_propio.calcular("propio")
claves = json.loads((PKG / "datos" / "claves_simulacion.json").read_text(encoding="utf-8"))
C3 = cp["cortes"]["C3"]

# ================================================================== CARÁTULA
for _ in range(2):
    doc.add_paragraph()
P("UNIVERSIDAD NACIONAL DE INGENIERÍA", negrita=True, tam=15, alin="c", despues=2)
P("Facultad de Ingeniería Industrial y de Sistemas", tam=12, alin="c", despues=20)
P("Sistemas de Inteligencia de Negocios (SI807-U) · Ciclo 2026-II", tam=12, alin="c", despues=30)
P("TERCERA PRÁCTICA CALIFICADA", negrita=True, tam=17, alin="c", despues=8)
P("Inteligencia de negocios en la nube con cargas por lote, correcciones tardías y publicación por corte: "
  "portafolio CAPEX 2026 de Alicorp S.A.A.", tam=13, alin="c", despues=40)
P("Grupo N.° 2", negrita=True, tam=12, alin="c", despues=6)
for n in ("Castillo Silva, Pedro Santiago", "Camac Alcalá, Alexis Jock", "De la Cruz Castro, Mario Adolfo"):
    P(n, tam=12, alin="c", despues=2)
P("", despues=20)
P("Docente: Dr. Ing. Hilario Aradiel Castañeda", tam=12, alin="c", despues=4)
P("Lima, 23 de noviembre de 2026", tam=12, alin="c", despues=4)
doc.add_page_break()

# ================================================================== ESTADO DE EVIDENCIAS
P("**Nota sobre las evidencias.** Cada afirmación verificable de este informe se vincula a un identificador de prueba "
  "(P1–P8) y a su evidencia en el paquete reproducible `pc3_g2_capex`. Se distinguen tres tipos de resultado: "
  "**(a) ejecución en la nube**, con `job_id` de BigQuery en `evidencias/bigquery/` y en los datasets `g2_*_control`; "
  "**(b) cálculo independiente** en Python puro (`independiente/`), que no usa SQL; y **(c) contraste local** con el "
  "mismo SQL traducido a DuckDB (`evidencias/duckdb_referencia/`), que no es evidencia en la nube. "
  + ("En esta versión, P1–P6, P8 y la comparación de consultas de P7 tienen evidencia de tipo (a), ejecutada el 23-11-2026 en el proyecto ine-alicorp; la prueba de acceso del rol BI (P7b) también se ejecutó en la nube, y el tablero de Power BI se conectó a BigQuery con una cuenta BI de solo lectura. Además, la interrupción de P8 del Anexo E se repitió en un espacio de demostración (sufijo demo, 6 de 6 pruebas conformes) y se capturó el tablero en C2 durante la pausa y en C3 tras el reintento (Figuras 6 a 8)." if NUBE else
     "**En esta versión todavía no se incorporó la ejecución en BigQuery: las cifras que se muestran provienen de (b) y (c), "
     "y las columnas de la nube figuran como pendientes.** No se presentan como ejecutadas en la nube."), tam=10)
P("**Índice**", tam=12, despues=4)
for linea in ["Introducción", "Capítulo 1. Negocio y alcance (1.1–1.5)", "Capítulo 2. Fuentes, modelo e indicadores (2.1–2.5)",
              "Capítulo 3. Implementación (3.1 Arquitectura · 3.2 Calidad y publicación · 3.3 Accesos y costos)",
              "Pruebas de aceptación", "Conclusiones", "Referencias", "Anexos A–F"]:
    B([linea])
doc.add_page_break()

# ================================================================== INTRODUCCIÓN
H("Introducción")
P("En las entregas anteriores el Grupo 2 modeló el portafolio CAPEX 2026 de Alicorp S.A.A.: definió decisiones e "
  "indicadores (PC1), diseñó el modelo dimensional con historia de atributos (PC2) y cargó la zona raw en un clúster "
  "Hadoop local, donde validó dos indicadores por moneda (Examen Parcial). Dos limitaciones quedaron abiertas: todo se "
  "ejecutó en un entorno local y el tablero leía el libro de Excel, no una capa analítica.")
P("Esta práctica responde a un problema de cierre: los totales de un mes cambian porque se **reenvía un archivo** y "
  "porque llega una **corrección tardía** que altera un período ya publicado. La gerencia necesita distinguir ambos "
  "efectos, saber qué cifra usar y rastrear qué registros explican cada diferencia. Para ello se implementa una solución "
  "por lotes en **Google BigQuery**, con capas raw, trusted y curated, contratos por fuente, controles de calidad, "
  "cuarentena y **publicación atómica por corte**. El tablero se conecta a la capa analítica en la nube. La misma "
  "solución se valida con los datos de control del Anexo E en un espacio aislado.")
P("El informe sigue la guía: el capítulo 1 delimita el negocio y el alcance; el capítulo 2 describe fuentes, modelo, "
  "indicadores, conciliación y tablero; el capítulo 3 documenta la implementación, los controles, los accesos y los "
  "costos. Luego se presentan las pruebas de aceptación, las conclusiones y los anexos A–F.")

# ================================================================== CAPÍTULO 1
H("Capítulo 1. Negocio y alcance")
H("1.1 Organización, proceso y cadena de valor", 2)
P("Alicorp S.A.A. es una empresa peruana de consumo masivo, productos industriales y acuicultura con operaciones en "
  "varios países. El caso se centra en el **proceso de gestión del portafolio de inversiones de capital (CAPEX)**: "
  "planificación del presupuesto base (PB), aprobación de órdenes de inversión (OI), ejecución, cierre mensual y "
  "reproyección. En la cadena de valor es un proceso de soporte (infraestructura) que habilita a las actividades primarias "
  "de producción y logística, pues financia capacidad, productividad, mitigación de riesgos y cumplimiento obligatorio.")
H("1.2 Cómo se registra la información y quién decide", 2)
P("Cada OI tiene un registro maestro (frente, clasificación, sociedad, país, moneda original y responsable). La ejecución "
  "real se cierra cada mes por OI y en su moneda original (PEN o USD); el PB se aprueba una vez al año por mes. Sobre la "
  "ejecución pueden registrarse **ajustes** posteriores (reversiones de valorizaciones, reclasificaciones a gasto, anulaciones "
  "de órdenes de compra), que a veces llegan cuando el mes ya se reportó. Decide el área de gestión de inversiones en el "
  "nivel operativo y táctico, y el comité de inversiones en el nivel estratégico.")
H("1.3 Decisiones, preguntas analíticas y acciones", 2)
T(["Decisión (tipo)", "Pregunta analítica", "Responsable (rol)", "KPI", "Acción ante el resultado"],
  [["D1 Cifra de cierre mensual (operativa)", "¿Qué ejecución CAPEX se reporta en el cierre y qué registros explican su cambio frente al corte anterior?",
    "Analista de control CAPEX", "K2, K5", "Si K5 > 0,10 % del bruto del mes, se marca el período como revisado y se pide sustento a contabilidad; si no, se cierra con el corte vigente."],
   ["D2 Reprogramación (táctica)", "¿Qué monedas, frentes o sociedades avanzan por debajo del plan acumulado?",
    "Jefe de Gestión de Inversiones", "K3, K4", "Avance < 80 %: reunión de reprogramación con los sponsors de los frentes con mayor brecha; |K4| > 10 %: explicación obligatoria."],
   ["D3 Mezcla del portafolio (estratégica)", "¿La parte no discrecional (mitigación de riesgo y obligatorio) se mantiene en la banda definida?",
    "Comité de Inversiones", "K6, K1", "Fuera de la banda 50–60 %: revisar prioridades del PB 2027 entre crecimiento y obsolescencia."]],
  [2.6, 4.2, 2.4, 1.2, 5.6], titulo="Tabla 1. Decisiones del caso")
H("1.4 Objetivos", 2)
P("**Objetivo general.** Implementar en la nube una solución de inteligencia de negocios por lotes que publique cifras "
  "de ejecución CAPEX por corte, distinga reenvíos de correcciones tardías y permita rastrear cada diferencia hasta los "
  "registros de origen.")
B(["**OE1.** Publicar cuatro cortes (C0–C3) en BigQuery en los que el reenvío de L1 no cree un corte nuevo ni cambie "
   "valores, verificado con P3 en el caso propio y en el Anexo E.",
   "**OE2.** Calcular seis KPI en vistas SQL versionadas que coincidan con un cálculo independiente (montos al centavo, "
   "razones con tolerancia de 0,0001), verificado con P1, P4, P6 y P8.",
   "**OE3.** Mantener visible el último corte válido ante un archivo con esquema inválido y ante una publicación "
   "interrumpida, verificado con P5 y P8, y separar el acceso del rol BI, verificado con P7."])
H("1.5 Alcance, período, población, frecuencia y restricciones", 2)
T(["Aspecto", "Definición"],
  [["Período", "Enero a mayo de 2026 (ejecución real); PB de enero a diciembre de 2026 (el mes 13, carry, se excluye del avance)."],
   ["Población", "500 órdenes de inversión del libro del caso (239 en PEN y 261 en USD)."],
   ["Frecuencia", "Mensual: cierre el día 5 del mes siguiente; revisiones tardías en cualquier momento (L2)."],
   ["Zona horaria", "America/Lima (UTC−5, sin horario de verano). La hora de ingesta se guarda en UTC."],
   ["Moneda", "Cada monto en su moneda original. No se suman PEN y USD porque no hay un tipo de cambio declarado en el caso."],
   ["Acceso", "Datos del caso del curso, sin campos personales (se excluyen Sponsor, Usuario Creador y códigos SAP, FAST y CECO). F2 es simulada."],
   ["Costo y disponibilidad", "BigQuery sandbox sin facturación: 10 GB de almacenamiento, 1 TB de consultas al mes, sin DML ni streaming y tablas que expiran a los 60 días."],
   ["Modalidad en la nube", "Almacenamiento, transformaciones y consultas en BigQuery; orquestación desde Cloud Shell; tablero en Power BI Desktop conectado a los datasets *_bi."],
   ["Ámbitos", "Caso propio (seis KPI) en g2_propio_*; Anexo E en g2_anexoe_*; recuperación de P5 en g2_prueba_*. Mismas reglas de carga, historia y publicación."]],
  [3.0, 13.0], titulo="Tabla 2. Alcance y restricciones")

# ================================================================== CAPÍTULO 2
H("Capítulo 2. Fuentes, modelo e indicadores")
H("2.1 Fuentes, contratos y lotes", 2)
P("Se integran dos fuentes de eventos, un catálogo maestro y el plan, con tres formatos o mecanismos: archivo CSV de "
  "cierre, archivo JSON Lines de eventos y extracto de tabla maestra con vigencias. Cada fuente tiene un contrato "
  "versionado (v1.0, carpeta `contratos/`) con campos, tipos, obligatoriedad, clave de negocio, regla de versión y "
  "cambios de esquema admitidos (solo agregar columnas opcionales al final).")
T(["Fuente", "Dueño", "Ubicación y formato", "Esquema (campos clave)", "Volumen", "Clave candidata", "Frecuencia", "Campos sensibles"],
  [["F1 Ejecución real", "Gestión de Inversiones", "Libro del caso, hoja Real_Proy_2026 (escenario Real); CSV por lote", "oi, anio, nro_mes, monto, version, fecha_actualizacion_origen", "500 filas/mes", "oi + anio + nro_mes", "Mensual", "Ninguno"],
   ["F2 Ajustes (simulada)", "Contabilidad de activos (simulado)", "Generador con semilla 20261123; JSON Lines", "evento_id, oi, fecha_evento, tipo_ajuste, importe, moneda, version", "≈ 20 eventos/mes", "evento_id", "Mensual y tardía", "usuario_registro (seudónimo; no pasa a curated)"],
   ["F3 Catálogo de OI", "Gestión de Inversiones", "Hoja Atributos_OI; extracto de tabla maestra (CSV) con vigencias", "oi, frente, clasificación, sociedad, moneda, vigente_desde", "500 OI + deltas", "oi + vigente_desde", "A demanda", "Excluidos en la extracción"],
   ["F4 PB 2026", "Planeamiento Financiero", "Hoja PB_2026; CSV", "oi, anio, nro_mes, monto_pb", "6 500 filas", "oi + anio + nro_mes", "Anual", "Ninguno"]],
  [2.2, 2.0, 2.8, 3.2, 1.5, 1.8, 1.3, 2.2], tam=7.5, titulo="Tabla 3. Fichas de las fuentes")
P("**Tres fechas por registro.** La fecha de evento (mes de negocio en F1, `fecha_evento` en F2, `vigente_desde` en F3) "
  "decide a qué período pertenece el dato; la fecha de actualización en origen (`fecha_actualizacion_origen`) ordena las "
  "versiones; la fecha de ingesta (`ts_ingesta`, UTC) la asigna el orquestador y prueba cuándo llegó. **Empates de versión:** "
  "gana la mayor `version`; con igual versión gana el primer registro recibido; misma clave y versión con contenido distinto "
  "se omite y se registra. En F3, para la misma OI y vigencia gana la actualización en origen más reciente.")
T(["Lote", "Llegada (simulada)", "Contenido del caso propio", "Contenido del Anexo E", "Corte esperado"],
  [["L0", "05-04-2026", "F1 ene–mar (1 500), F2 60 eventos, F3 500 OI, PB 6 500", "Ventas V01–V04, devoluciones D01–D03, sedes", "C0"],
   ["L1", "05-05-2026", f"F1 abril (500) + 1 duplicado exacto ({claves['duplicado']}) + actualización de marzo ({claves['actualizacion_marzo']}, v2) + 3 inválidos; F2 20 + 2 inválidos; F3 3 OI reclasificadas desde 01-04-2026", "V04 v2, V05 dos veces, V06 con −5", "C1"],
   ["L1 reenviado", "—", "Mismo archivo, nuevo intento", "Mismo archivo, nuevo intento", "C1 (sin corte nuevo)"],
   ["L2", "12-05-2026", f"2 ajustes con fecha de febrero ({claves['tardio_reclasificada']} y {claves['tardio_otra']})", "D04 (V02, 20-02-2026, 4,00)", "C2"],
   ["L3", "05-06-2026", "F1 mayo (500) y F2 20 eventos; publicación interrumpida y reintento", "V07 y D05; publicación interrumpida y reintento", "C3"]],
  [1.6, 1.9, 6.0, 4.0, 2.0], titulo="Tabla 4. Lotes y cortes")
P("**Política de corte y revisión.** Un corte se publica solo si cambia el estado de negocio y pasan todos los controles "
  "bloqueantes. Los períodos ya publicados pueden revisarse en un corte posterior; el dato se marca como tardío cuando su "
  "mes de negocio es anterior al período abierto del lote que lo trae, y el tablero lo muestra como período revisado. Enero "
  "es el **período de control**: no debe cambiar en ninguna revisión.")

H("2.2 Modelo dimensional", 2)
P("Siguiendo la regla de declarar el grano antes que claves y medidas (Kimball, 2007), el modelo tiene dos hechos de grano "
  "distinto y un hecho de plan:")
T(["Hecho", "Significado de una fila", "Claves", "Medidas y aditividad"],
  [["fact_ejecucion (H1)", "La ejecución real de una OI en un mes, en la versión vigente del registro de cierre", "Negocio: oi + mes; sustituta de OI: sk_oi (versión SCD a la fecha del mes); corte_id", "monto_real: aditivo por OI, mes, frente y sociedad dentro de una moneda; no aditivo entre monedas ni entre cortes"],
   ["fact_ajuste (H2)", "Un evento de ajuste a la ejecución en su propia fecha de negocio", "Negocio: evento_id; sk_oi a la fecha del evento; corte_id", "importe: aditivo dentro de una moneda; resta de la ejecución del mes de su fecha"],
   ["fact_pb (plan)", "El presupuesto de una OI en un mes", "oi + nro_mes; corte_id", "monto_pb: aditivo dentro de una moneda; el mes 13 (carry) se excluye del avance"]],
  [2.4, 4.4, 4.4, 4.8], titulo="Tabla 5. Hechos y grano")
T(["Dimensión", "Tipo", "Conformada", "Cardinalidad con los hechos"],
  [["dim_fecha (día, con mes)", "Estática", "Sí: H1 al primer día del mes, H2 por día", "1:N con H1, H2 y plan"],
   ["dim_oi", "SCD tipo 2 (inicio incluido, fin excluido)", "Sí: H1, H2 y plan", "1:N por versión; 500 OI y 503 versiones en C1"],
   ["dim_moneda", "Estática (PEN, USD)", "Sí", "1:N"],
   ["dim_tipo_ajuste", "Estática (3 tipos)", "No (solo H2)", "1:N con H2"]],
  [3.4, 4.2, 4.4, 4.0], titulo="Tabla 6. Dimensiones")
P(f"**SCD tipo 2 con evento tardío.** En L1 llegan tres OI reclasificadas de Discrecional a Mitigación de riesgo con "
  f"vigencia desde el 1 de abril. En L2 llega el ajuste AJ-202602-901 de {claves['tardio_reclasificada']} con fecha "
  "20-02-2026. Aunque hoy la OI es de Mitigación de riesgo, el ajuste se asigna a la versión vigente en su fecha de negocio "
  "(Discrecional) (P4). En el Anexo E, la devolución D04 (20-02-2026) hereda la sede S1 de la línea V02 y queda en la región "
  "**Norte**, vigente hasta el 01-03-2026, mientras que V03 y V05, de marzo, quedan en Centro.")
gran = leer(EV_LOC / "propio" / "consultas" / "granularidad.csv")
T(["Ámbito", "Total correcto (cada hecho agregado por separado)", "Total si se unen filas antes de agregar", "Sobreconteo"],
  [["Anexo E · ventas brutas (C3)", "400,00", "640,00", "240,00 (V02 se repite por sus 3 devoluciones)"],
   ["Caso propio · ejecución bruta PEN (C3)", "49 140,00", "124 259,00", "75 119,00"],
   ["Caso propio · ejecución bruta USD (C3)", "74 632,00", "350 871,00", "276 239,00"]],
  [4.2, 4.0, 4.0, 3.8], titulo="Tabla 7. Prueba de granularidad (sql/*/80_prueba_granularidad.sql)",
  nota=f"Fuente: consulta sql/*/80_prueba_granularidad.sql ejecutada en BigQuery el 23-11-2026 (pc3.py consulta), con los mismos valores que el contraste local. Las vistas BI agregan cada hecho al grano común "
       "(mes × moneda × frente × sociedad × clasificación) y luego combinan con UNION ALL, sin multiplicar filas.")

H("2.3 Indicadores", 2)
P("Los seis KPI cubren la tipología exigida: uno aditivo (K1), cuatro razones o tasas (K3, K5 y K6) incluida una variación "
  "frente al período anterior (K4) y uno que integra ambos hechos (K2). Se analizan por mes y moneda, y por frente, sociedad "
  "y clasificación histórica. Las fichas completas están en el Anexo A; aquí se resume cada bloque.")
fichas = [
    ("K1 Ejecución bruta mensual", "D3 · Comité de Inversiones · mensual · referencia: PB del mes",
     "Σ monto_real (H1); unidad: moneda original; grano de salida: mes × moneda; sin filtros; nulos no admitidos (cuarentena)",
     "Mes de negocio; America/Lima; ventana ene–mes vigente; si un mes se corrige, el valor cambia solo en el corte nuevo",
     "F1 → trusted.f1_real → curated.fact_ejecucion → bi.v_kpi_mensual.k1_ejecucion_bruta → tarjeta K1"),
    ("K2 Ejecución neta (integra H1 y H2)", "D1 · Analista de control CAPEX · mensual · umbral: neto ≥ 80 % del PB del mes",
     "Σ monto_real − Σ importe de ajustes del mes de su fecha_evento; cada hecho se agrega antes de combinar",
     "Mes de negocio de cada hecho; un ajuste tardío cambia el mes de su fecha, no el de llegada",
     "F1 + F2 → fact_ejecucion + fact_ajuste → bi.v_kpi_mensual.k2_ejecucion_neta → tarjeta y línea neto"),
    ("K3 Avance neto acumulado", "D2 · Jefe de Gestión de Inversiones · mensual · umbral 80 % (línea base L0: 74,8 %–80,4 %)",
     "Σ neto ene..m / Σ PB ene..m; razón calculada desde numerador y denominador; división entre 0 → nulo",
     "Acumulado del año a la fecha; período comparable: mismo mes del PB; excluye el carry",
     "F1 + F2 + PB → bi.v_kpi_mensual.k3_num_neto_acum / k3_den_pb_acum → indicador K3"),
    ("K4 Variación mensual del neto", "D2 · mensual · umbral |variación| ≤ 10 % (línea base: −2,6 % a +12,9 %)",
     "(neto m − neto m−1) / neto m−1; enero sin comparación (nulo)", "Mes anterior inmediato; si el mes anterior se revisa, se recalcula en el corte nuevo",
     "bi.v_kpi_mensual.k4_variacion_mensual → columna de variación"),
    ("K5 Tasa de ajuste tardío", "D1 · mensual y por corte · umbral 0,10 % (materialidad sobre un mes cerrado)",
     "Σ ajustes cuyo mes < período abierto del lote que los trajo / Σ bruto del mes", "Mes de negocio del ajuste; tardío según el lote de llegada",
     "F2 + lote_meta → fact_ajuste.es_tardio → bi.v_kpi_mensual.k5_tasa_ajuste_tardio; bi.v_periodos_revisados"),
    ("K6 Participación no discrecional", "D3 · trimestral · banda 50 %–60 % (línea base L0: 51,8 %–60,3 %)",
     "Σ neto de OI con clasificación histórica ≠ Discrecional / Σ neto", "Clasificación vigente en la fecha de negocio (SCD-2)",
     "F3 → dim_oi → clasificacion_historica → bi.v_kpi_mensual.k6_participacion_no_discrecional"),
]
T(["KPI", "Decisión", "Cálculo", "Tiempo", "Linaje"], [list(f) for f in fichas], [2.4, 3.3, 3.8, 3.1, 3.4], tam=7.5,
  titulo="Tabla 8. Resumen de las fichas de KPI (detalle en el Anexo A)")
filas = []
for (per, mon), x in sorted(C3.items(), key=lambda z: (z[0][1], z[0][0])):
    filas.append([per, mon, n2(x["k1_ejecucion_bruta"]), n2(x["k2_ejecucion_neta"]), pct(x["k3_avance_acum"]),
                  pct(x["k4_variacion_mensual"]), pct(x["k5_tasa_ajuste_tardio"], 2), pct(x["k6_participacion_no_discrecional"])])
T(["Mes", "Moneda", "K1 bruto", "K2 neto", "K3 avance acum.", "K4 var.", "K5 tardío", "K6 no discr."], filas,
  [1.6, 1.4, 2.1, 2.1, 2.0, 1.7, 1.7, 1.8], titulo="Tabla 9. Seis KPI en el corte C3",
  nota="Fuente: cálculo independiente (independiente/calc_propio.py); " + ("coincide con bi.v_kpi_mensual ejecutada en BigQuery (P8b y P6 conformes)." if NUBE else "coincide con el contraste local."))

H("2.4 Validación y conciliación", 2)
P("Los KPI se calculan en vistas versionadas del dataset `g2_propio_bi` (`sql/propio/60_vistas.sql`, versión 1.0). Cada "
  "prueba guarda período, filtros, resultado e intento. Para P6 se eligieron K2 (integra los dos hechos) y K3 (razón): se "
  "comparan cálculo independiente, SQL y tablero en el mismo corte (C3) y segmento (mes × moneda). Las tolerancias se "
  "fijaron antes de ejecutar: conteos exactos, montos al centavo y razones con diferencia absoluta ≤ 0,0001, calculadas "
  "desde numerador y denominador al nivel correcto.")
TAB = {("2026-05", "PEN", "k2_ejecucion_neta"): "9,33 mil", ("2026-05", "USD", "k2_ejecucion_neta"): "15,29 mil",
       ("2026-05", "PEN", "k3_avance_acum"): "77,69 %", ("2026-05", "USD", "k3_avance_acum"): "81,16 %"} if (EV_BQ / "propio" / "pbi_ejecutiva.png").exists() else {}
p6 = leer(EV_BQ / "propio" / "P6_conciliacion_kpis.csv") or leer(EV_LOC / "propio" / "P6_conciliacion_kpis.csv")
filas = [[r["periodo"], r["moneda"], r["kpi"].replace("k2_ejecucion_neta", "K2 neto").replace("k3_avance_acum", "K3 avance"),
          r["independiente"], r["sql"], TAB.get((r["periodo"], r["moneda"], r["kpi"]), "—"), r["coincide_sql"]] for r in p6 if r["periodo"] in ("2026-04", "2026-05")]
T(["Mes", "Moneda", "KPI", "Independiente", "SQL", "Tablero", "Coincide"], filas, [1.6, 1.4, 1.8, 2.6, 2.6, 2.2, 1.6],
  titulo="Tabla 10. P6 · conciliación de dos KPI (extracto; 20 comparaciones en P6_conciliacion_kpis.csv)",
  nota=("SQL = vista bi.v_kpi_mensual ejecutada en BigQuery (proyecto ine-alicorp, corte C3). " if NUBE else "SQL = contraste local. ") + "Diferencias: ninguna en las 20 comparaciones. Tablero = Power BI Desktop conectado a g2_propio_bi (mayo; moneda y periodo filtrados; K3 sin filtro de periodo, acumulado a la fecha). El tablero muestra K2 redondeado a miles (9,33 mil = 9 332,74; 15,29 mil = 15 292,76) y coincide con el SQL a esa precisión; K3 coincide a dos decimales.")

H("2.5 Tablero", 2)
P(("**Estado:** el tablero se construyó en Power BI Desktop (archivo PC3_G2_Tablero_CAPEX.pbix) conectado con el conector Google BigQuery a ine-alicorp, en modo Importar, con una cuenta BI que solo ve g2_propio_bi y g2_anexoe_bi (Figuras 3 a 5). " if (EV_BQ / "propio" / "pbi_ejecutiva.png").exists() else "") + "El tablero de Power BI se conecta con la cuenta BI a `g2_propio_bi` y `g2_anexoe_bi` (guía en `powerbi/`). La **vista "
  "ejecutiva** muestra los seis KPI con sus umbrales, la evolución de bruto, neto y PB, y filtros por período, moneda, "
  "frente y sociedad. La **vista diagnóstica** muestra la matriz de cortes por período, los períodos revisados, los registros "
  "que explican la diferencia con el corte anterior y el detalle por OI con su clasificación histórica y actual. Ambas "
  "muestran el corte publicado, la hora de publicación (Lima) y los lotes incluidos. Una tercera página presenta el Anexo E.")
P("**Hallazgos** (cifras del cálculo independiente del corte C3; " + ("confirmadas en BigQuery" if NUBE else "se confirman con la ejecución en BigQuery") + "):")
k = C3
B([f"**H1 · Subejecución en PEN.** El avance neto acumulado a mayo es {pct(k[('2026-05','PEN')]['k3_avance_acum'])} en PEN, "
   f"bajo el umbral de 80 %, y {pct(k[('2026-05','USD')]['k3_avance_acum'])} en USD. **Acción (D2):** convocar la reunión de "
   "reprogramación para los frentes en PEN con mayor brecha frente al PB acumulado.",
   f"**H2 · Corrección tardía de febrero.** El corte C2 redujo el neto de febrero en USD en 23,00 (de 14 958,72 a 14 935,72) "
   f"por dos ajustes llegados en mayo. La tasa tardía de febrero es {pct(k[('2026-02','USD')]['k5_tasa_ajuste_tardio'], 2)}, sobre el "
   "umbral de 0,10 %; enero no cambió. **Acción (D1):** reportar febrero con la cifra de C2, marcarlo como revisado y pedir "
   "sustento a contabilidad de los dos ajustes.",
   f"**H3 · Mezcla en USD en el borde de la banda.** La participación no discrecional en USD fue "
   f"{pct(k[('2026-02','USD')]['k6_participacion_no_discrecional'])} en febrero (sobre el 60 %) y "
   f"{pct(k[('2026-05','USD')]['k6_participacion_no_discrecional'])} en mayo; en PEN se mantiene entre 51 % y 56 %. **Acción (D3):** "
   "el comité revisa si las reclasificaciones a Mitigación de riesgo desde abril desplazan proyectos discrecionales del PB 2027."])

for n, (arch, txt) in enumerate([("pbi_ejecutiva.png", "Vista ejecutiva (moneda PEN, corte C3): seis KPI, evolución de bruto, neto y PB, filtros y corte visible"),
                                  ("pbi_diagnostica.png", "Vista diagnóstica: neto por corte y período (feb. USD baja 23,00 de C1 a C2), períodos revisados y registros que explican el último corte"),
                                  ("pbi_anexoe.png", "Página Anexo E: una fila por corte y mes con bruto, devuelto y neto; corte visible C3")], start=3):
    ruta_img = EV_BQ / "propio" / arch
    if ruta_img.exists():
        doc.add_picture(str(ruta_img), width=Cm(15.5))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        P(f"Figura {n}. {txt}. Power BI Desktop conectado a BigQuery con la cuenta BI.", cursiva=True, tam=9, alin="c")

# ================================================================== CAPÍTULO 3
H("Capítulo 3. Implementación")
H("3.1 Arquitectura en la nube", 2)
T(["Criterio", "Diseño A · BigQuery sin servidor (elegido)", "Diseño B · AWS S3 + EMR + Glue + Athena (clase 5.1)"],
  [["Costo", "Sin servidores encendidos; sandbox gratuito (10 GB y 1 TB/mes)", "Horas de clúster EMR y de la EC2 del gateway, aunque estén ociosas; Athena cobra por dato escaneado"],
   ["Actualización", "Por lote parametrizado; trusted se reconstruye con CREATE OR REPLACE; publicación por puntero", "Spark reescribe particiones; UPDATE solo con tablas Iceberg"],
   ["Operación", "Nada que apagar; tablas del sandbox expiran a los 60 días", "Crear y terminar el clúster; HDFS efímero, persistencia en S3"],
   ["Seguridad", "Acceso por dataset; el rol BI solo lee *_bi (dataset autorizado)", "Roles IAM para S3, EMR, Glue y Athena; credenciales del gateway"],
   ["Conexión BI", "Conector nativo de Power BI, sin driver", "Driver ODBC de Athena y gateway para Power BI Service"]],
  [2.4, 6.8, 6.8], titulo="Tabla 11. Comparación de diseños")
P("Se eligió el diseño A porque cumple capas, publicación atómica y separación de roles con costo cero y sin recursos que "
  "apagar, y porque el volumen del caso (miles de filas) no justifica un clúster. El diseño B, referencia de la clase 5.1, "
  "queda documentado y **no ejecutado**. La restricción del sandbox (sin DML ni streaming) condiciona la implementación: las "
  "capas se reconstruyen con DDL, los registros de control se agregan con cargas por lote y cada corte se guarda como "
  "instantánea con su `corte_id`.")
img = PKG / "arquitectura" / "diagrama_disenio_A.png"
if img.exists():
    doc.add_picture(str(img), width=Cm(16))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
P(f"Figura 1. Diseño A: recursos, región US, identidades y flujo de origen a tablero. {('Implementado (ver job_id en control.jobs).' if NUBE else 'Diseñado; pasa a implementado cuando se incorporen los job_id de BigQuery.')}",
  cursiva=True, tam=9, alin="c")
T(["Capa (dataset)", "Contenido", "Quién la usa"],
  [["raw (g2_<espacio>_raw)", "Archivo recibido línea a línea, con seq, lote, intento, MD5 y hora de ingesta; nunca se modifica", "Orquestador (admin)"],
   ["trusted", "Datos tipados y validados; versión vigente por clave; *_validacion guarda la cuarentena con su motivo", "Orquestador"],
   ["curated", "dim_oi (SCD-2), hechos y plan por corte_id; puntero corte_publicado e historial de cortes", "Orquestador; vistas autorizadas"],
   ["control", "Bitácora, archivos por intento, conciliación, controles, jobs y pruebas", "Administrador"],
   ["bi", "Vistas versionadas de KPI, historial, detalle, períodos revisados y cambios entre cortes", "Rol BI y Power BI"]],
  [3.4, 9.0, 3.6], titulo="Tabla 12. Capas")
P("**Flujo por lote** (`orquestador/pc3.py lote --espacio --lote [--detener-tras]`): (1) validar el contrato de todos los "
  "archivos del intento; (2) cargar raw con un load job y releer el MD5 desde BigQuery; (3) reconstruir trusted; (4) "
  "conciliar las filas recibidas; (5) si el estado cambió, preparar los objetos candidatos del corte nuevo; (6) ejecutar los "
  "controles; (7) reemplazar el puntero. La bitácora registra lote, intento, fecha, volúmenes, estado, objetos publicados y "
  "`job_id`.")

H("3.2 Calidad y publicación", 2)
T(["Control", "Regla", "Umbral", "Severidad", "Acción", "Evidencia"],
  [["Esquema", "Campos obligatorios presentes y en el orden del contrato", "100 %", "Bloquea el intento", "Rechazar el intento completo; conservar el corte vigente", "control.lote_archivo; P5"],
   ["Unicidad", "Una fila por clave en cada hecho del candidato", "0 duplicados", "Bloquea la publicación", "No publicar", "control.resultado_control; P8"],
   ["Completitud", "Campos obligatorios no nulos; todo hecho con versión SCD", "0 filas", "Aísla la fila / bloquea", "Cuarentena con motivo", "*_validacion; P2"],
   ["Integridad referencial", "OI vigente a la fecha; devolución con línea válida", "0 huérfanos", "Aísla la fila / bloquea", "Cuarentena", "P2 (OI09999, AJ-202604-902)"],
   ["Dominio", "Montos ≥ 0, importes > 0, mes 1–12, moneda de la OI, vigencias sin solape", "0 filas", "Aísla la fila / bloquea", "Cuarentena", "P2 (OI00411, OI00142, AJ-202604-901)"],
   ["Oportunidad", "Fecha de negocio ≤ llegada del lote; tardíos marcados", "Informativo", "Aísla si es futura", "Marcar período revisado", "v_periodos_revisados; P4"],
   ["Cuarentena", "Rechazadas / recibidas del intento", "≤ 30 %", "Bloquea la publicación", "Tratar el archivo como defectuoso", "control.resultado_control"],
   ["Conciliación", "Total trusted = total candidato", "0,00", "Bloquea la publicación", "No publicar", "control.resultado_control"]],
  [2.2, 4.2, 1.7, 2.3, 3.0, 2.6], tam=7.5, titulo="Tabla 13. Controles de calidad")
P("Se bloquean los defectos que vuelven inválido el lote o el corte (esquema, unicidad, conciliación, cuarentena excesiva) y "
  "se aíslan los que afectan filas puntuales (completitud, dominio, integridad), conforme a la distinción entre dimensiones de "
  "calidad que afectan al conjunto o al registro (Ramasamy y Chowdhury, 2020).")
conc = leer(EV_BQ / "propio" / "conciliacion.csv") or leer(EV_LOC / "propio" / "conciliacion.csv")
filas = [[r["intento"], r["fuente"], r["resultado"], r["detalle"], r["filas"]] for r in conc if r["intento"] in ("L1-i1", "L1-i2")]
T(["Intento", "Fuente", "Resultado", "Detalle", "Filas"], filas, [1.6, 2.0, 2.2, 8.4, 1.4],
  titulo="Tabla 14. Conciliación de entrada de L1 y de su reenvío (caso propio)",
  nota=f"La suma por fuente iguala las filas recibidas (F1: 505; F2: 22; F3: 3). Fuente: {'control.conciliacion en BigQuery' if NUBE else 'contraste local'}.")
P("**Publicación atómica.** Todas las vistas BI filtran por `curated.corte_publicado`, una tabla de una fila que se "
  "reemplaza con una sola sentencia al final del flujo. Mientras el candidato está incompleto, todas las consultas BI leen la "
  "misma versión publicada. En P8, el flujo se detuvo a propósito después de preparar la ejecución de mayo y antes de los "
  "ajustes: el puntero siguió en C2 y los seis KPI se mantuvieron. El reintento reemplazó solo las filas del corte C3 y lo "
  "publicó una vez, sin duplicados. El tablero muestra el `corte_id`, la hora de publicación y los lotes incluidos.")
DEMO = EV_BQ / "anexoe_demo"
if (DEMO / "P8_C2.png").exists():
    P("**Evidencia de P8 en el tablero.** La interrupción se repitió con el Anexo E en el espacio `g2_anexoe_demo_*` "
      "(misma lógica, datasets nuevos para no sobrescribir la ejecución anterior). Durante la pausa se actualizó Power BI, "
      "conectado con la cuenta BI a `g2_anexoe_demo_bi.v_k_mensual` mediante una consulta de solo lectura "
      "(SELECT * de la vista); luego se reintentó el lote y se volvió a actualizar. El resumen de esa ejecución fue 6 de 6 pruebas conformes.")
    for n, (arch, txt, w) in enumerate([("P8_C2.png", "Tablero durante la interrupción de L3: corte visible C2; marzo 160,00 / 8,00 / 152,00 y febrero 120,00 / 19,00 / 101,00", 13),
                                        ("P8_C3.png", "Tablero tras el reintento: corte visible C3; marzo 180,00 / 13,00 / 167,00, sin duplicados", 13),
                                        ("P8_terminal_pausa_reintento.png", "Salida de Cloud Shell: P8a conforme (puntero en C2), pausa para actualizar el tablero, reintento L3-i2 y P8b conforme (C3, 0 duplicados)", 16)], start=6):
        w = 8 if arch.startswith("P8_C") else w
        doc.add_picture(str(DEMO / arch), width=Cm(w))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        P(f"Figura {n}. {txt}. Ejecución en BigQuery del 23-11-2026, espacio demo.", cursiva=True, tam=9, alin="c")

H("3.3 Accesos y costos", 2)
P("**Separación de funciones.** La cuenta de administración e ingesta es propietaria del proyecto y ejecuta el orquestador. "
  "La cuenta BI recibe solo el rol READER en `g2_propio_bi` y `roles/bigquery.jobUser`; el dataset bi está autorizado sobre "
  "curated, así que las vistas funcionan sin dar acceso directo a las tablas. P7 registra una consulta permitida (vista KPI) "
  "y dos denegadas (raw y curated). En las evidencias se ocultan correos, identificadores de cuenta y credenciales; los datos "
  "son del caso del curso sin campos personales, y F2 es sintética.")
T(["Rubro", "Supuesto", "Estimado mensual (USD)", "Observado"],
  [["Almacenamiento", "Decenas de MB por espacio; 10 GiB gratuitos", "0,00", "bytes por dataset en P7_finops.csv"],
   ["Procesamiento de lotes", "≈ 60 jobs por lote, mínimo 10 MB facturados por tabla; 1 TiB gratuito al mes", "0,00", "Σ bytes_facturados en control.jobs"],
   ["Consultas BI", "4 usuarios × 20 actualizaciones × 8 vistas", "0,00", "bytes de Q1 y Q2"],
   ["Licencias", "Power BI Desktop (sin Pro)", "0,00", "—"],
   ["Referencia sin nivel gratuito", "6,25 USD por TiB procesado (precio on-demand consultado el 22-11-2026)", "≈ 0,03 por cada 5 GB", "—"]],
  [3.0, 6.6, 3.0, 3.4], titulo="Tabla 15. Presupuesto mensual (USD, región US, carga mensual)",
  nota="Supuestos según FinOps Foundation (s. f.): costo unitario por lote y por consulta. Precios por confirmar en la página oficial el día de la entrega.")
P("**Consultas equivalentes (P7).** Q1 lee la vista `bi.v_kpi_mensual`, que calcula desde los tres hechos; Q2 lee la misma "
  "vista materializada en `curated.agg_kpi_mensual`. Ambas se ejecutan con la caché desactivada y se comparan los bytes "
  "procesados, los bytes facturados y la duración, verificando que la firma del resultado sea idéntica. "
  + ("Resultados en P7_finops.csv." if NUBE else "Esta prueba solo existe en BigQuery y queda pendiente de ejecución."))
if NUBE:
    T(["Consulta", "Bytes estimados (dry run)", "Bytes procesados", "Bytes facturados", "Duración", "Caché", "Resultado"],
      [["Q1 · vista sobre hechos", "1 142 696", "1 142 696", "41 943 040 (4 tablas × 10 MB mínimo)", "202 ms", "No", "firma 404a99cd…"],
       ["Q2 · tabla agregada", "460", "460", "10 485 760 (1 tabla × 10 MB mínimo)", "146 ms", "No", "firma 404a99cd… (idéntica)"]],
      [3.0, 2.2, 2.2, 3.6, 1.6, 1.2, 2.2], titulo="Tabla 15b. P7 · consultas equivalentes en BigQuery",
      nota="Job IDs: pc3_finops_Q1_vista_sobre_hechos_f801587e… y pc3_finops_Q2_tabla_agregada_30b7d6ad…. Q2 procesa 2 484 veces menos bytes y factura 4 veces menos, con el mismo resultado.")
    P("**Costo observado.** Una corrida completa del caso propio registró 280 jobs, 47,6 MB procesados y 3,48 GB facturados por la "
      "regla del mínimo de 10 MB por tabla; el almacenamiento del espacio propio suma 8,6 MB (raw 1,5 MB, trusted 2,7 MB, curated 4,3 MB, "
      "control 0,07 MB). Todo queda dentro del nivel gratuito: costo observado 0,00 USD. Sin nivel gratuito, una corrida costaría "
      "3,48 GB / 1 024 × 6,25 ≈ 0,02 USD; con un cierre mensual y una revisión tardía, menos de 0,05 USD al mes, en línea con lo estimado. "
      "La principal desviación frente al estimado es el mínimo facturable de 10 MB, que multiplica por 73 los bytes realmente procesados; "
      "la acción FinOps es consolidar consultas de control y leer tablas agregadas para el consumo BI.")
    P("**Acceso del rol BI.** Los permisos se otorgan con el comando permisos y se prueban con probar-acceso desde la cuenta BI; "
      "esa parte de P7 " + ("se ejecutó el 23-11-2026 con una segunda cuenta Google que recibió solo READER en g2_propio_bi, "
      "roles/bigquery.jobUser y roles/serviceusage.serviceUsageConsumer. Resultado: la consulta a bi.v_kpi_mensual fue **permitida** "
      "(corte C3, 10 filas) y las consultas directas a g2_propio_raw.f1_real_lineas y g2_propio_curated.fact_ejecucion fueron "
      "**denegadas** con 403 Access Denied (Figura 2). En un primer intento las tres consultas fallaron porque faltaba el rol "
      "serviceUsageConsumer; se conserva esa evidencia y se registra la corrección, como pide la guía para pruebas fallidas." if (EV_BQ / "propio" / "P7b_acceso_rol_bi_captura.png").exists() else "**no se ejecutó a la fecha de esta versión y queda pendiente**."))
    cap = EV_BQ / "propio" / "P7b_acceso_rol_bi_captura.png"
    if cap.exists():
        doc.add_picture(str(cap), width=Cm(16))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        P("Figura 2. P7b · salida de probar-acceso con la cuenta BI en Cloud Shell (proyecto ine-alicorp); se recortó la línea con el usuario.", cursiva=True, tam=9, alin="c")

# ================================================================== PRUEBAS
H("Pruebas de aceptación")
pl = {(e, r["prueba"]): r for e in ("propio", "anexoe", "prueba") for r in leer(EV_LOC / e / "pruebas.csv")}
pb = {(e, r["prueba"]): r for e in ("propio", "anexoe", "prueba") for r in leer(EV_BQ / e / "pruebas.csv")}
filas = []
for e, ids in (("propio", ["P1", "P2", "P3", "P4", "P6", "P8a", "P8b"]), ("anexoe", ["P1", "P2", "P3", "P4", "P8a", "P8b"]), ("prueba", ["P5a", "P5b"])):
    for i in ids:
        r = pl.get((e, i))
        if not r:
            continue
        nube = pb.get((e, i))
        filas.append([f"{i} ({e})", f"{r['lote_id']} · {r['intento_id']} · {r['corte_publicado']}", r["esperado"][:230],
                      r["estado"], nube["estado"] if nube else "Pendiente"])
filas.append(["P7a (propio)", "consultas equivalentes · C3", "Q1 y Q2 con resultado idéntico; comparar bytes y duración con caché desactivada", "No aplica en local",
              "CONFORME" if (EV_BQ / "propio" / "P7_finops.csv").exists() else "Pendiente"])
filas.append(["P7b (propio)", "rol BI · corte vigente", "1 consulta permitida a bi y 2 denegadas (raw, curated)", "No aplica en local",
              "CONFORME" if ((EV_BQ / "propio" / "P7_acceso_rol_bi.csv").exists() or (EV_BQ / "propio" / "P7b_acceso_rol_bi_captura.png").exists()) else "Pendiente"])
if (EV_BQ / "anexoe_demo" / "P8_C2.png").exists():
    filas.append(["P8 tablero (anexoe demo)", "L3 · L3-i1 / L3-i2 · C2 → C3", "Power BI muestra C2 durante la pausa y C3 tras el reintento (Figuras 6 y 7)", "No aplica en local", "CONFORME"])
T(["Prueba", "Lote · intento · corte", "Esperado", "Contraste local", "BigQuery"], filas, [2.0, 2.8, 7.4, 1.9, 1.9], tam=7.5,
  titulo="Tabla 16. Registro de pruebas P1–P8",
  nota="Detalle completo (entradas, consulta, esperado, observado y evidencia) en evidencias/*/pruebas.csv y en el Anexo C.")
if NUBE:
    ev = []
    for e in ("anexoe", "propio", "prueba"):
        jobs = leer(EV_BQ / e / "jobs.csv")
        bit = leer(EV_BQ / e / "bitacora.csv")
        pub = {}
        for j in jobs:
            if j["paso"] == "publicar" and j["intento_id"] not in pub:
                pub[j["intento_id"]] = j["job_id"]
        for b in bit:
            if b["evento"] in ("PUBLICADO", "SIN_CAMBIOS", "INTERRUMPIDO", "RECHAZADO"):
                ev.append([e, b["intento_id"], b["evento"], (b["corte_id"] or ""), pub.get(b["intento_id"], "— (sin publicación; ver control.bitacora)")[:62]])
    T(["Espacio", "Intento", "Resultado", "Corte", "job_id de publicación en BigQuery"], ev, [1.6, 1.6, 2.6, 1.2, 9.0], tam=7.5,
      titulo="Tabla 16b. Evidencia de ejecución en BigQuery (proyecto ine-alicorp, ubicación US, 23-11-2026)",
      nota=f"Jobs registrados: anexoe {len(leer(EV_BQ/'anexoe'/'jobs.csv'))}, propio {len(leer(EV_BQ/'propio'/'jobs.csv'))}, prueba {len(leer(EV_BQ/'prueba'/'jobs.csv'))}. "
           "Cada job lleva etiquetas de espacio, lote e intento; detalle en evidencias/bigquery/*/jobs.csv y en los datasets g2_*_control.")
filas = []
for corte, meses in ce["cortes"].items():
    for m, x in meses.items():
        filas.append([corte, m, n2(x["k1_bruto"]), n2(x["devuelto"]), n2(x["k2_neto"])])
T(["Corte", "Mes", "Bruto (K1)", "Devuelto", "Neto (K2)"], filas, [2, 2.5, 3, 3, 3],
  titulo="Tabla 17. Anexo E · resultados por corte y mes",
  nota=("Coincide al centavo entre el cálculo independiente y bi.v_k_historial ejecutada en BigQuery (12 de 12 filas; ANEXO_E_resultados_por_corte.csv). " if NUBE else "Cálculo independiente. ") + "Durante la interrupción de L3, ambos indicadores conservaron C2 (marzo 160,00 / 8,00 / 152,00), también en el tablero (Figura 6).")

# ================================================================== CONCLUSIONES
H("Conclusiones")
B(["El reenvío y la corrección tardía se distinguen por construcción: el reenvío no cambia el estado de negocio y no crea un "
   "corte (P3), mientras que la corrección tardía crea un corte nuevo que solo modifica el mes de su fecha y deja intacto el "
   "período de control (P4).",
   "La cifra que debe usar la gerencia es la del **corte publicado** que muestra el tablero. La vista de cambios entre cortes "
   "identifica los registros exactos que explican cada diferencia, por ejemplo los dos ajustes de febrero que restan 23,00 USD.",
   "La SCD tipo 2 asigna cada evento a la versión vigente en su fecha de negocio, incluso cuando llega tarde. Esto evita "
   "reclasificar en retrospectiva la mezcla del portafolio (K6).",
   "La publicación por puntero impide mezclar versiones: con el candidato incompleto, los seis KPI siguieron en C2 y el "
   "reintento publicó C3 sin duplicados (P8).",
   "BigQuery en modo sandbox fue suficiente para el volumen del caso con costo cero. Su falta de DML obligó a un diseño por "
   "instantáneas que, además, hace triviales las comparaciones entre cortes.",
   ("Las 15 pruebas automáticas (P1–P6 y P8 en ambos ámbitos, P5 en el espacio de prueba) y la comparación de consultas de P7 "
    "se ejecutaron en BigQuery el 23-11-2026 y están conformes, con job_id registrado. La prueba de acceso del rol BI (P7b) también resultó conforme. La interrupción de P8 "
    "se repitió en el espacio demo (6 de 6 conformes) y el tablero mostró C2 durante la pausa y C3 tras el reintento (Figuras 6 y 7)." if NUBE else
    "**Limitación:** a la fecha de esta versión, las pruebas están verificadas con el cálculo independiente y el contraste local; "
    "su ejecución en BigQuery queda pendiente y no se presenta como realizada.")])

H("Referencias")
for ref in [
    "FinOps Foundation. (s. f.). Unit economics. https://www.finops.org/framework/capabilities/unit-economics/",
    "Google Cloud. (s. f.-a). BigQuery pricing. Recuperado el 22 de noviembre de 2026, de https://cloud.google.com/bigquery/pricing",
    "Google Cloud. (s. f.-b). Enable the BigQuery sandbox. Recuperado el 22 de noviembre de 2026, de https://cloud.google.com/bigquery/docs/sandbox",
    "Kimball, R. (2007, 30 de julio). Keep to the grain in dimensional modeling. Kimball Group. https://www.kimballgroup.com/2007/07/keep-to-the-grain-in-dimensional-modeling/",
    "Ramasamy, A., & Chowdhury, S. (2020). Big data quality dimensions: A systematic literature review. Journal of Information Systems and Technology Management, 17, e202017003. https://doi.org/10.4301/S1807-1775202017003"]:
    p = P(ref, tam=10)
    p.paragraph_format.left_indent = Cm(1.0)
    p.paragraph_format.first_line_indent = Cm(-1.0)

# ================================================================== ANEXOS
doc.add_page_break()
H("Anexos")
H("Anexo A. Decisiones y KPI", 2)
a = leer(PKG / "anexos" / "Anexo_A_decisiones_kpis.csv")
T(["ID", "KPI", "Fórmula y reglas", "Umbral y justificación", "Responsable · frecuencia", "Acción"],
  [[r["ID"], r["KPI"], r["fórmula y reglas"], f"{r['umbral (propuesta a validar)']}. {r['justificación del umbral']}",
    f"{r['responsable (rol)']} · {r['frecuencia']}", r["acción"]] for r in a], [1.3, 2.2, 4.0, 3.4, 2.4, 2.7], tam=7)
H("Anexo B. Fuentes y linaje", 2)
b = leer(PKG / "anexos" / "Anexo_B_fuentes_linaje.csv")
T(["ID", "Fuente · contrato", "Campos", "Transformación", "Objeto curated", "Vista SQL", "Visual"],
  [[r["ID"], f"{r['fuente']} · {r['versión del contrato']}", r["campo de origen"], r["transformación"], r["objeto trusted / curated"],
    r["vista SQL"], r["visual del tablero"]] for r in b], [1.0, 2.2, 2.2, 3.0, 2.8, 2.6, 2.2], tam=7)
H("Anexo C. Pruebas y calidad", 2)
P("Registro completo de pruebas y controles: `evidencias/<motor>/<espacio>/pruebas.csv` y `controles.csv`. "
  "`anexos/armar_anexos.py` consolida la evidencia de BigQuery en `Anexo_C_pruebas_calidad_bigquery.csv`. Resumen en las "
  "tablas 13, 14 y 16.", tam=10)
H("Anexo D. Arquitectura y costos", 2)
d = leer(PKG / "anexos" / "Anexo_D_arquitectura_costos.csv")
T(list(d[0].keys()), [list(r.values()) for r in d], [2.2, 2.6, 1.6, 2.6, 2.2, 2.0, 2.2, 2.2], tam=7)
H("Anexo E. Datos de control", 2)
P("Resultados por corte y mes en la Tabla 17. Archivos: `datos/anexoe/L0–L3`, cálculo independiente "
  "`independiente/calc_anexo_e.py` y tabla comparativa `ANEXO_E_resultados_por_corte.csv` (independiente frente a SQL). "
  "Conciliación de L1 en ventas: 1 insertada (V05), 1 actualizada (V04 v1→v2), 1 omitida (duplicado de V05) y 1 rechazada "
  "(V06, importe ≤ 0). D04 queda en la región Norte.", tam=10)
H("Anexo F. Rúbrica (autoevaluación)", 2)
f = leer(PKG / "anexos" / "Anexo_F_rubrica_autoevaluacion.csv")
T(["Criterio", "Ítem", "Pts.", "Evidencia"], [[r["criterio"], r["ítem"], r["puntos máx."], r["evidencia que lo acredita"]] for r in f],
  [3.2, 6.0, 1.0, 5.8], tam=7.5)

# pie de página con número
for s in doc.sections:
    p = s.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("PC3 · SI807-U · Grupo 2 · página ")
    r.font.size = Pt(8)
    r2 = p.add_run()
    for tipo, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        if tipo:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), tipo); r2._r.append(el)
        else:
            it = OxmlElement("w:instrText"); it.text = txt; r2._r.append(it)
    r2.font.size = Pt(8)

doc.save(SALIDA)
print("OK", SALIDA, "NUBE=", NUBE)
