"""Copiloto de soluciones de pago de Banco Cuy de Oro: interfaz Streamlit para el especialista de negocio.

Ejecutar desde la raíz del proyecto (con el .env del Laboratorio 6 y la sesión de Azure iniciada):

    uv run streamlit run app_streamlit.py

Lineamientos del proyecto que atiende esta interfaz:
- Usuario: el especialista de negocio (asesor) que atiende el caso del cliente.
- 3.2: "mostrar la información utilizada para la generación de la respuesta". Debajo de cada respuesta, el
  bloque "Información utilizada" muestra las fuentes citadas y las herramientas ejecutadas con su dato clave.
- Human in the loop: cuando el agente va a registrar una solicitud, el especialista revisa los datos exactos y
  pulsa Registrar solicitud o Cancelar; sin ese clic no se registra. Queda en el span hitl.approval
  (hitl.approver = "asesor"), en la misma traza que la consulta.

El interruptor "Mostrar detalles técnicos" añade la observabilidad: trace_id, modelo y estado de las trazas.
Las trazas se envían a Application Insights igual en ambos modos. Datos 100 % sintéticos.
"""

import pandas as pd
import streamlit as st

from dsc.app import recursos as modulo_recursos
from dsc.app.bucle import BucleAsync
from dsc.app.informacion import resumir_invocaciones, verificar_citas
from dsc.app.presentacion import separar_fuente
from dsc.hitl.pasos import TurnoConAprobacion, iniciar_turno, resolver_turno

st.set_page_config(page_title="Copiloto de soluciones de pago · Banco Cuy de Oro",
                   page_icon=":material/account_balance:")

SIN_RESPUESTA = "No pude completar la respuesta. ¿Puedes reformular la consulta?"
AVATARES = {"user": ":material/badge:", "assistant": ":material/support_agent:"}    # especialista y copiloto
EJEMPLOS = (
    "El cliente tiene el crédito CEF-0001 y le redujeron el sueldo. ¿Qué soluciones puede solicitar?",
    "¿Qué documentos necesita un cliente dependiente para una reprogramación y cuánto demora la respuesta?",
    "¿Se cobra algo por consolidar deudas?",
)


@st.cache_resource
def obtener_bucle() -> BucleAsync:
    return BucleAsync()


@st.cache_resource(show_spinner="Conectando con Azure y preparando el agente…")
def obtener_recursos() -> modulo_recursos.RecursosApp:
    return obtener_bucle().ejecutar(modulo_recursos.crear_recursos())


recursos = obtener_recursos()
bucle = obtener_bucle()
estado = st.session_state


def nueva_conversacion() -> None:
    estado.sesion = recursos.agente.create_session()
    estado.mensajes = []          # {"rol", "texto", "aprobaciones", "herramientas", "trace_id"}
    estado.turno = None           # TurnoConAprobacion esperando la decisión del especialista
    estado.decisiones = {}        # call_id → True / False
    estado.inicio_registro = 0    # posición del registro de Tools al empezar el turno
    estado.error = None


if "sesion" not in estado:
    nueva_conversacion()


def borrar_solicitudes() -> None:
    """Borra las solicitudes de prueba y reinicia la numeración (SOL-00001). También empieza una conversación
    nueva: si no, el agente recordaría solicitudes que ya no existen."""
    recursos.repositorio_solicitudes.vaciar()
    nueva_conversacion()


def cerrar_turno(turno: TurnoConAprobacion) -> None:
    """Guarda el turno pendiente o agrega la respuesta final, con las Tools que ejecutó todo el turno."""
    if turno.esperando_aprobacion:
        estado.turno, estado.decisiones = turno, {}
        return
    texto = turno.texto or SIN_RESPUESTA
    invocaciones = recursos.registro.invocaciones_desde(estado.inicio_registro)
    estado.mensajes.append({
        "rol": "assistant", "texto": texto,
        "aprobaciones": turno.resultado.resumen_decisiones(), "trace_id": turno.trace_id,
        "herramientas": resumir_invocaciones(invocaciones),
        # Cada fuente citada, contrastada con los fragmentos que la búsqueda devolvió en este turno.
        "citas": verificar_citas(separar_fuente(texto)[1], invocaciones, recursos.documentos),
    })
    estado.turno, estado.decisiones = None, {}


def ejecutar(corutina) -> None:
    try:
        cerrar_turno(bucle.ejecutar(corutina))
    except Exception as exc:                          # se muestra el error y la conversación sigue
        estado.turno, estado.decisiones = None, {}
        estado.error = f"{type(exc).__name__}: {exc}"


def decidir(call_id: str | None, aprobada: bool) -> None:
    estado.decisiones[call_id] = aprobada
    turno = estado.turno
    if all(s.call_id in estado.decisiones for s in turno.pendientes):
        with st.spinner("Aplicando la decisión…"):
            ejecutar(resolver_turno(recursos.agente, turno, dict(estado.decisiones), sesion=estado.sesion,
                                    politica=recursos.politica))
    st.rerun()


def etiqueta_aprobacion(aprobacion: dict) -> str:
    if not aprobacion["automatica"]:
        return "confirmaste el registro." if aprobacion["aprobada"] else "cancelaste el registro: no se registró."
    if aprobacion["aprobada"]:
        return "registrada sin confirmación (regla automática)."
    return aprobacion["motivo"]


def lineas_citas(citas: list[dict]) -> list[str]:
    """Cada fuente citada y, debajo, si cada sección se recuperó en este turno."""
    lineas = []
    for cita in citas:
        lineas.append(f"- {cita['cita']}")
        for s in cita["secciones"]:
            marca = ("✓ recuperada en este turno" if s["recuperada"]
                     else "⚠ no recuperada en este turno: revisar de dónde sale")
            documento = s["documento"].split()[0]          # "Política", "Procedimiento" o "Catálogo"
            lineas.append(f"    - {documento}, sección {s['seccion']}: {marca}")
        if not cita["secciones"]:
            lineas.append("    - No se pudo identificar el documento y la sección citados.")
    return lineas


def mostrar_informacion_utilizada(citas: list[dict], herramientas: list[str]) -> None:
    """Lineamientos 3.2: fuentes citadas (contrastadas con lo recuperado) y herramientas ejecutadas."""
    if not citas and not herramientas:
        return
    partes = [f"{len(citas)} {'fuente' if len(citas) == 1 else 'fuentes'}"] if citas else []
    if herramientas:
        partes.append(f"{len(herramientas)} {'herramienta' if len(herramientas) == 1 else 'herramientas'}")
    if any(not s["recuperada"] for c in citas for s in c["secciones"]):
        partes.append("⚠ revisar citas")
    with st.expander(f"Información utilizada: {' · '.join(partes)}"):
        if citas:
            st.markdown("**Fuentes citadas en la respuesta**\n" + "\n".join(lineas_citas(citas)))
        if herramientas:
            st.markdown("**Herramientas ejecutadas**\n" + "\n".join(f"- {h}" for h in herramientas))


# ---------------------------------------------------------------- barra lateral

with st.sidebar:
    st.header("Banco Cuy de Oro")
    st.caption("Copiloto de soluciones de pago de préstamos personales para especialistas de negocio. "
               "Datos 100 % sintéticos.")
    tecnico = st.toggle("Mostrar detalles técnicos", key="detalles_tecnicos",
                        help="Observabilidad: trace_id de cada respuesta, modelo y estado de las trazas.")
    if tecnico:
        politica = recursos.politica
        st.markdown(f"**Modelo:** `{recursos.modelo}`  \n**Trazas:** {recursos.trazas}")
        st.markdown(f"**Requieren confirmación del {politica.aprobador}:** "
                    + ", ".join(f"`{t}`" for t in politica.tools))
        if politica.auto_activa:
            st.markdown(f"**Sin confirmación (regla automática):** {', '.join(politica.auto_soluciones)} "
                        f"hasta {politica.auto_plazo_maximo_meses} meses")
    st.button("Nueva conversación", on_click=nueva_conversacion, use_container_width=True,
              disabled=estado.turno is not None)
    st.subheader("Solicitudes registradas")
    solicitudes = recursos.repositorio_solicitudes.listar()
    if solicitudes:
        st.dataframe(pd.DataFrame([s.model_dump(include={"numero_solicitud", "id_credito_sintetico", "solucion"})
                                   for s in solicitudes]), hide_index=True)
        st.button("Borrar solicitudes", on_click=borrar_solicitudes, use_container_width=True,
                  disabled=estado.turno is not None,
                  help="Borra las solicitudes de prueba, reinicia la numeración y empieza una conversación nueva.")
    else:
        st.caption("Aún no hay solicitudes.")


# ---------------------------------------------------------------- conversación

st.title("Copiloto de soluciones de pago")

if not estado.mensajes and estado.turno is None:
    st.markdown("Describe el caso del cliente que estás atendiendo: código del crédito, situación y lo que "
                "necesita. El copiloto consulta los sistemas y documentos del banco y te indica las opciones, "
                "los próximos pasos y la información utilizada.")
    st.caption("Ejemplos de consulta")
    for i, ejemplo in enumerate(EJEMPLOS):
        if st.button(ejemplo, key=f"ejemplo-{i}", use_container_width=True):
            estado.pendiente_enviar = ejemplo
            st.rerun()

for mensaje in estado.mensajes:
    with st.chat_message(mensaje["rol"], avatar=AVATARES[mensaje["rol"]]):
        if mensaje["rol"] != "assistant":
            st.markdown(mensaje["texto"])
            continue
        # La fuente se muestra en "Información utilizada", no repetida al final del texto.
        texto, fuentes = separar_fuente(mensaje["texto"])
        st.markdown(texto)
        for aprobacion in mensaje.get("aprobaciones") or []:
            st.caption(f"Solicitud: {etiqueta_aprobacion(aprobacion)}")
        citas = mensaje.get("citas")
        if citas is None:                                  # sin verificación guardada: solo las fuentes
            citas = [{"cita": f, "secciones": []} for f in fuentes]
        mostrar_informacion_utilizada(citas, mensaje.get("herramientas") or [])
        if tecnico and mensaje.get("trace_id"):
            st.caption(f"Traza: `{mensaje['trace_id']}`")

if estado.error:
    st.error("No se pudo completar la consulta en este momento. Inténtalo de nuevo.")
    if tecnico:
        st.caption(f"Detalle: {estado.error}")
    estado.error = None

turno = estado.turno
if turno is not None:
    with st.chat_message("assistant", avatar=AVATARES["assistant"]):
        st.markdown("**Confirma el registro antes de continuar**")
        for solicitud in turno.pendientes:
            with st.container(border=True):
                st.markdown(solicitud.descripcion())
                decision = estado.decisiones.get(solicitud.call_id)
                if decision is not None:
                    st.caption("Registro confirmado" if decision else "Registro cancelado")
                    continue
                confirmar, cancelar = st.columns(2)
                if confirmar.button("Registrar solicitud", key=f"confirmar-{solicitud.call_id}", type="primary",
                                    use_container_width=True):
                    decidir(solicitud.call_id, True)
                if cancelar.button("Cancelar", key=f"cancelar-{solicitud.call_id}", use_container_width=True):
                    decidir(solicitud.call_id, False)

consulta = st.chat_input("Escribe la consulta del caso…" if turno is None
                         else "Primero confirma o cancela el registro", disabled=turno is not None)
consulta = consulta or estado.pop("pendiente_enviar", None)     # escrita o elegida entre los ejemplos
if consulta:
    estado.mensajes.append({"rol": "user", "texto": consulta})
    estado.inicio_registro = len(recursos.registro)
    with st.chat_message("user", avatar=AVATARES["user"]):
        st.markdown(consulta)
    with st.chat_message("assistant", avatar=AVATARES["assistant"]), st.spinner("Consultando…"):
        ejecutar(iniciar_turno(recursos.agente, consulta, sesion=estado.sesion, politica=recursos.politica))
    st.rerun()
