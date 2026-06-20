"""
Rutas Flask - Sistema de Gestión Áulica
"""

from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash, session
from models.database import db, Locacion, HorarioLocacion, Aula, Asignacion, Equipamiento, AulaEquipamiento, Carrera, Materia, Periodo, Reporte
from services.logica import validar_asignacion, virtualizar_asignacion, deshacer_virtualizacion, sugerir_aulas, detectar_conflictos_periodo, obtener_alternativas_conflicto, calcular_estado_aula
from services.parser_excel import parsear_excel
from services.reportes import generar_reporte_excel, generar_reporte_completo
from datetime import date, datetime, timedelta
import csv, io, os, json, sys


def get_data_path():
    """Retorna el path para archivos de datos (escribible)."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


bp = Blueprint("main", __name__)



@bp.route("/")
def index():
    total_locaciones = Locacion.query.count()
    total_aulas = Aula.query.count()
    total_asignaciones = Asignacion.query.filter_by(virtualizada=False).count()
    total_virtualizadas = Asignacion.query.filter_by(virtualizada=True).count()

    total_conflictos = 0
    periodos = Periodo.query.all()
    for periodo in periodos:
        conflictos = detectar_conflictos_periodo(periodo.idPeriodo)
        total_conflictos += len(conflictos)

    return render_template("index.html",
        total_locaciones=total_locaciones,
        total_aulas=total_aulas,
        total_asignaciones=total_asignaciones,
        total_virtualizadas=total_virtualizadas,
        total_conflictos=total_conflictos,
    )



@bp.route("/locaciones")
def locaciones():
    todas = Locacion.query.order_by(Locacion.nombre).all()
    return render_template("locaciones.html", locaciones=todas)


@bp.route("/locaciones/nueva", methods=["GET", "POST"])
def nueva_locacion():
    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        direccion = request.form["direccion"].strip()
        preferencia_uso = request.form.get("preferencia_uso", "").strip()

        if Locacion.query.filter_by(nombre=nombre).first():
            flash("Ya existe una locación con ese nombre.", "error")
            return redirect(url_for("main.nueva_locacion"))

        loc = Locacion(nombre=nombre, direccion=direccion, preferencia_uso=preferencia_uso or None)
        db.session.add(loc)
        db.session.flush()

        dias = request.form.getlist("dia_semana[]")
        aperturas = request.form.getlist("hora_apertura[]")
        cierres = request.form.getlist("hora_cierre[]")
        for dia, ap, ci in zip(dias, aperturas, cierres):
            if dia and ap and ci:
                h = HorarioLocacion(id_locacion=loc.id_locacion,
                                    dia_semana=int(dia),
                                    hora_apertura=ap,
                                    hora_cierre=ci)
                db.session.add(h)

        db.session.commit()
        flash(f"Locación '{nombre}' creada correctamente.", "success")
        return redirect(url_for("main.locaciones"))

    return render_template("locacion_form.html", locacion=None)


@bp.route("/locaciones/<int:id>/editar", methods=["GET", "POST"])
def editar_locacion(id):
    loc = Locacion.query.get_or_404(id)
    if request.method == "POST":
        loc.nombre = request.form["nombre"].strip()
        loc.direccion = request.form["direccion"].strip()
        loc.preferencia_uso = request.form.get("preferencia_uso", "").strip() or None

        HorarioLocacion.query.filter_by(id_locacion=id).delete()
        dias = request.form.getlist("dia_semana[]")
        aperturas = request.form.getlist("hora_apertura[]")
        cierres = request.form.getlist("hora_cierre[]")
        for dia, ap, ci in zip(dias, aperturas, cierres):
            if dia and ap and ci:
                h = HorarioLocacion(id_locacion=id, dia_semana=int(dia),
                                    hora_apertura=ap, hora_cierre=ci)
                db.session.add(h)

        db.session.commit()
        flash("Locación actualizada.", "success")
        return redirect(url_for("main.locaciones"))

    return render_template("locacion_form.html", locacion=loc)


@bp.route("/locaciones/<int:id>/eliminar", methods=["POST"])
def eliminar_locacion(id):
    loc = Locacion.query.get_or_404(id)
    for aula in loc.aulas:
        if Asignacion.query.filter_by(id_aula=aula.id_aula, virtualizada=False).count() > 0:
            flash("No se puede eliminar: hay aulas con asignaciones activas.", "error")
            return redirect(url_for("main.locaciones"))
    db.session.delete(loc)
    db.session.commit()
    flash("Locación eliminada.", "success")
    return redirect(url_for("main.locaciones"))



@bp.route("/aulas")
def aulas():
    id_loc = request.args.get("locacion", type=int)
    capacidad_min = request.args.get("capacidad_min", type=int)
    query = Aula.query
    if id_loc:
        query = query.filter_by(id_locacion=id_loc)
    if capacidad_min:
        query = query.filter(Aula.capacidad >= capacidad_min)
    todas = query.order_by(Aula.nombre).all()
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    return render_template("aulas.html", aulas=todas, locaciones=locaciones,
                           filtro_locacion=id_loc, filtro_capacidad=capacidad_min)


@bp.route("/aulas/nueva", methods=["GET", "POST"])
def nueva_aula():
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    equipamientos = Equipamiento.query.order_by(Equipamiento.nombre).all()
    todas_aulas = Aula.query.order_by(Aula.nombre).all()

    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        id_locacion = int(request.form["id_locacion"])
        capacidad = int(request.form["capacidad"])
        abrible = "abrible" in request.form
        es_posgrado = "esPosgrado" in request.form
        id_adyacente = request.form.get("id_aula_adyacente") or None
        if id_adyacente:
            id_adyacente = int(id_adyacente)

        aula = Aula(nombre=nombre, id_locacion=id_locacion, capacidad=capacidad,
                    abrible=abrible, id_aula_adyacente=id_adyacente, esPosgrado=es_posgrado)
        db.session.add(aula)
        db.session.flush()

        ids_equip = request.form.getlist("equip_id[]")
        cantidades = request.form.getlist("equip_cantidad[]")
        ids_filtrados = [eid for eid in ids_equip if eid]
        if len(ids_filtrados) != len(set(ids_filtrados)):
            db.session.rollback()
            flash("No se puede agregar el mismo equipamiento más de una vez.", "error")
            return render_template("aula_form.html", aula=None, locaciones=locaciones,
                                   equipamientos=equipamientos, todas_aulas=todas_aulas)
        for eid, cant in zip(ids_equip, cantidades):
            if eid and cant:
                ae = AulaEquipamiento(id_aula=aula.id_aula,
                                      id_equipamiento=int(eid),
                                      cantidad=int(cant))
                db.session.add(ae)

        db.session.commit()
        flash(f"Aula '{nombre}' creada.", "success")
        return redirect(url_for("main.aulas"))

    return render_template("aula_form.html", aula=None, locaciones=locaciones,
                           equipamientos=equipamientos, todas_aulas=todas_aulas)


@bp.route("/aulas/<int:id>/editar", methods=["GET", "POST"])
def editar_aula(id):
    aula = Aula.query.get_or_404(id)
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    equipamientos = Equipamiento.query.order_by(Equipamiento.nombre).all()
    todas_aulas = Aula.query.filter(Aula.id_aula != id).order_by(Aula.nombre).all()

    if request.method == "POST":
        aula.nombre = request.form["nombre"].strip()
        aula.id_locacion = int(request.form["id_locacion"])
        aula.capacidad = int(request.form["capacidad"])
        aula.abrible = "abrible" in request.form
        aula.esPosgrado = "esPosgrado" in request.form
        id_adyacente = request.form.get("id_aula_adyacente") or None
        aula.id_aula_adyacente = int(id_adyacente) if id_adyacente else None

        AulaEquipamiento.query.filter_by(id_aula=id).delete()
        ids_equip = request.form.getlist("equip_id[]")
        cantidades = request.form.getlist("equip_cantidad[]")
        ids_filtrados = [eid for eid in ids_equip if eid]
        if len(ids_filtrados) != len(set(ids_filtrados)):
            db.session.rollback()
            flash("No se puede agregar el mismo equipamiento más de una vez.", "error")
            return render_template("aula_form.html", aula=aula, locaciones=locaciones,
                                   equipamientos=equipamientos, todas_aulas=todas_aulas)
        for eid, cant in zip(ids_equip, cantidades):
            if eid and cant:
                ae = AulaEquipamiento(id_aula=id, id_equipamiento=int(eid), cantidad=int(cant))
                db.session.add(ae)

        db.session.commit()
        flash("Aula actualizada.", "success")
        return redirect(url_for("main.aulas"))

    return render_template("aula_form.html", aula=aula, locaciones=locaciones,
                           equipamientos=equipamientos, todas_aulas=todas_aulas)


@bp.route("/aulas/<int:id>/eliminar", methods=["POST"])
def eliminar_aula(id):
    aula = Aula.query.get_or_404(id)
    if Asignacion.query.filter_by(id_aula=id, virtualizada=False).count() > 0:
        flash("No se puede eliminar: el aula tiene asignaciones activas.", "error")
        return redirect(url_for("main.aulas"))
    db.session.delete(aula)
    db.session.commit()
    flash("Aula eliminada.", "success")
    return redirect(url_for("main.aulas"))


@bp.route("/aulas/estados")
def estados_aulas():
    """Muestra los estados de las aulas para un periodo seleccionado."""
    from models.database import Periodo

    filtroPeriodo = request.args.get("periodo", type=int)
    filtroLocacion = request.args.get("locacion", type=int)

    periodos = Periodo.query.order_by(Periodo.anio.desc(), Periodo.cuatrimestre).all()
    locaciones = Locacion.query.order_by(Locacion.nombre).all()

    aulas = []
    if filtroPeriodo:
        queryAulas = Aula.query
        if filtroLocacion:
            queryAulas = queryAulas.filter_by(id_locacion=filtroLocacion)
        listaAulas = queryAulas.order_by(Aula.nombre).all()

        for aula in listaAulas:
            estado = calcular_estado_aula(aula.id_aula, filtroPeriodo)
            asignaciones = Asignacion.query.filter_by(
                id_aula=aula.id_aula,
                idPeriodo=filtroPeriodo,
                virtualizada=False
            ).order_by(Asignacion.dia_semana, Asignacion.hora_inicio).all()
            aulas.append({
                "aula": aula,
                "estado": estado,
                "asignaciones": asignaciones,
            })

    return render_template("aulas_estados.html",
                           aulas=aulas,
                           periodos=periodos,
                           locaciones=locaciones,
                           filtroPeriodo=filtroPeriodo,
                           filtroLocacion=filtroLocacion)



@bp.route("/equipamientos")
def equipamientos():
    todos = Equipamiento.query.order_by(Equipamiento.nombre).all()
    return render_template("equipamientos.html", equipamientos=todos)


@bp.route("/equipamientos/nuevo", methods=["POST"])
def nuevo_equipamiento():
    nombre = request.form["nombre"].strip()
    if nombre:
        if not Equipamiento.query.filter_by(nombre=nombre).first():
            db.session.add(Equipamiento(nombre=nombre))
            db.session.commit()
            flash(f"Equipamiento '{nombre}' creado.", "success")
        else:
            flash("Ya existe ese equipamiento.", "error")
    return redirect(url_for("main.equipamientos"))


@bp.route("/equipamientos/<int:id>/eliminar", methods=["POST"])
def eliminar_equipamiento(id):
    eq = Equipamiento.query.get_or_404(id)
    db.session.delete(eq)
    db.session.commit()
    flash("Equipamiento eliminado.", "success")
    return redirect(url_for("main.equipamientos"))



@bp.route("/asignaciones")
def asignaciones():
    id_loc = request.args.get("locacion", type=int)
    tipo = request.args.get("tipo")
    dia = request.args.get("dia", type=int)

    query = Asignacion.query.join(Aula)
    if id_loc:
        query = query.filter(Aula.id_locacion == id_loc)
    if tipo:
        query = query.filter(Asignacion.tipo_uso == tipo)
    if dia:
        query = query.filter(Asignacion.dia_semana == dia)

    todas = query.order_by(Asignacion.dia_semana, Asignacion.hora_inicio).all()
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    return render_template("asignaciones.html", asignaciones=todas, locaciones=locaciones,
                           filtro_locacion=id_loc, filtro_tipo=tipo, filtro_dia=dia)


@bp.route("/asignaciones/nueva", methods=["GET", "POST"])
def nueva_asignacion():
    aulas = Aula.query.order_by(Aula.nombre).all()
    equipamientos = Equipamiento.query.order_by(Equipamiento.nombre).all()

    if request.method == "POST":
        id_aula_raw = request.form.get("id_aula")
        id_aula = int(id_aula_raw) if id_aula_raw else None
        tipo_uso = request.form["tipo_uso"]
        materia_codigo = request.form.get("materia_codigo", "").strip() or None
        evento_codigo = request.form.get("evento_codigo", "").strip() or None
        docente = request.form.get("docente_responsable", "").strip() or None
        dia_semana = int(request.form["dia_semana"])
        hora_inicio = request.form["hora_inicio"]
        hora_fin = request.form["hora_fin"]
        fecha_inicio = datetime.strptime(request.form["fecha_inicio"], "%Y-%m-%d").date()
        fecha_fin = datetime.strptime(request.form["fecha_fin"], "%Y-%m-%d").date()
        cantidad = int(request.form["cantidad_asistentes"])
        prioridad = "prioridad_secretaria" in request.form
        link_virtual = request.form.get("linkVirtual", "").strip() or None

        if id_aula:
            resultado = validar_asignacion(id_aula, dia_semana, hora_inicio, hora_fin, cantidad)

            if not resultado["valido"]:
                for err in resultado["errores"]:
                    flash(err, "error")
                return render_template("asignacion_form.html", asignacion=None,
                                       aulas=aulas, equipamientos=equipamientos)
        else:
            resultado = {"valido": True, "errores": [], "advertencias": []}

        es_virtual = id_aula is None

        asig = Asignacion(
            id_aula=id_aula, tipo_uso=tipo_uso,
            materia_codigo=materia_codigo, evento_codigo=evento_codigo,
            docente_responsable=docente, dia_semana=dia_semana,
            hora_inicio=hora_inicio, hora_fin=hora_fin,
            fecha_inicio=fecha_inicio, fecha_fin=fecha_fin,
            cantidad_asistentes=cantidad, prioridad_secretaria=prioridad,
            virtualizada=es_virtual, linkVirtual=link_virtual
        )
        db.session.add(asig)
        db.session.commit()

        for adv in resultado["advertencias"]:
            flash(adv, "warning")

        flash("Asignación creada correctamente.", "success")
        return redirect(url_for("main.asignaciones"))

    return render_template("asignacion_form.html", asignacion=None,
                           aulas=aulas, equipamientos=equipamientos)


@bp.route("/asignaciones/<int:id>/editar", methods=["GET", "POST"])
def editar_asignacion(id):
    asig = Asignacion.query.get_or_404(id)
    aulas = Aula.query.order_by(Aula.nombre).all()
    equipamientos = Equipamiento.query.order_by(Equipamiento.nombre).all()

    if request.method == "POST":
        id_aula_raw = request.form.get("id_aula")
        id_aula = int(id_aula_raw) if id_aula_raw else None
        dia_semana = int(request.form["dia_semana"])
        hora_inicio = request.form["hora_inicio"]
        hora_fin = request.form["hora_fin"]
        cantidad = int(request.form["cantidad_asistentes"])
        link_virtual = request.form.get("linkVirtual", "").strip() or None

        if id_aula:
            resultado = validar_asignacion(id_aula, dia_semana, hora_inicio, hora_fin,
                                           cantidad, excluir_id=id)
            if not resultado["valido"]:
                for err in resultado["errores"]:
                    flash(err, "error")
                return render_template("asignacion_form.html", asignacion=asig,
                                       aulas=aulas, equipamientos=equipamientos)
        else:
            resultado = {"valido": True, "errores": [], "advertencias": []}

        es_virtual = id_aula is None

        asig.id_aula = id_aula
        asig.tipo_uso = request.form["tipo_uso"]
        asig.materia_codigo = request.form.get("materia_codigo", "").strip() or None
        asig.evento_codigo = request.form.get("evento_codigo", "").strip() or None
        asig.docente_responsable = request.form.get("docente_responsable", "").strip() or None
        asig.dia_semana = dia_semana
        asig.hora_inicio = hora_inicio
        asig.hora_fin = hora_fin
        asig.fecha_inicio = datetime.strptime(request.form["fecha_inicio"], "%Y-%m-%d").date()
        asig.fecha_fin = datetime.strptime(request.form["fecha_fin"], "%Y-%m-%d").date()
        asig.cantidad_asistentes = cantidad
        asig.prioridad_secretaria = "prioridad_secretaria" in request.form
        asig.virtualizada = es_virtual
        asig.linkVirtual = link_virtual
        db.session.commit()

        for adv in resultado["advertencias"]:
            flash(adv, "warning")
        flash("Asignación actualizada.", "success")
        return redirect(url_for("main.asignaciones"))

    return render_template("asignacion_form.html", asignacion=asig,
                           aulas=aulas, equipamientos=equipamientos)


@bp.route("/asignaciones/<int:id>/eliminar", methods=["POST"])
def eliminar_asignacion(id):
    asig = Asignacion.query.get_or_404(id)
    db.session.delete(asig)
    db.session.commit()
    flash("Asignación eliminada.", "success")
    return redirect(url_for("main.asignaciones"))


@bp.route("/asignaciones/<int:id>/virtualizar", methods=["POST"])
def virtualizar(id):
    resultado = virtualizar_asignacion(id)
    flash(resultado["mensaje"], "success" if resultado["ok"] else "error")
    return redirect(url_for("main.asignaciones"))


@bp.route("/asignaciones/<int:id>/deshacer_virtualizacion", methods=["POST"])
def deshacer_virt(id):
    resultado = deshacer_virtualizacion(id)
    flash(resultado["mensaje"], "success" if resultado["ok"] else "error")
    return redirect(url_for("main.asignaciones"))



@bp.route("/exportar/csv")
def exportar_csv():
    asignaciones = Asignacion.query.join(Aula).all()
    dias = {1: "Lunes", 2: "Martes", 3: "Miércoles",
            4: "Jueves", 5: "Viernes", 6: "Sábado", 7: "Domingo"}

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Aula", "Locacion", "Tipo", "Materia/Evento",
                     "Docente", "Dia", "Hora Inicio", "Hora Fin",
                     "Fecha Inicio", "Fecha Fin", "Asistentes",
                     "Prioridad Secretaria", "Virtualizada"])

    for a in asignaciones:
        materia = Materia.query.get(a.idMateria) if a.idMateria else None
        materiaTexto = f"{a.materia_codigo} - {materia.nombre}" if materia else (a.materia_codigo or a.evento_codigo or "")
        
        writer.writerow([
            a.id_asignacion,
            a.aula.nombre if a.aula else "",
            a.aula.locacion.nombre if a.aula and a.aula.locacion else "",
            a.tipo_uso,
            materiaTexto,
            a.docente_responsable or "",
            dias.get(a.dia_semana, ""),
            a.hora_inicio, a.hora_fin,
            a.fecha_inicio, a.fecha_fin,
            a.cantidad_asistentes,
            "Sí" if a.prioridad_secretaria else "No",
            "Sí" if a.virtualizada else "No",
        ])

    from flask import Response
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=asignaciones.csv"}
    )



@bp.route("/api/sugerir_aulas")
def api_sugerir_aulas():
    dia = request.args.get("dia", type=int)
    hora_inicio = request.args.get("hora_inicio")
    hora_fin = request.args.get("hora_fin")
    cantidad = request.args.get("cantidad", type=int, default=1)

    if not (dia and hora_inicio and hora_fin):
        return jsonify([])

    sugeridas = sugerir_aulas(dia, hora_inicio, hora_fin, cantidad)
    return jsonify(sugeridas)



@bp.route("/importar", methods=["GET", "POST"])
def importar():
    """Maneja la carga y parseo de archivos Excel.

    GET: Muestra el formulario de upload.
    POST: Parsea el archivo y muestra la previsualizacion.
    """
    carreras = Carrera.query.order_by(Carrera.nombre).all()

    if request.method == "POST":
        archivo = request.files.get("archivo")
        if not archivo or archivo.filename == "":
            flash("Debes seleccionar un archivo.", "error")
            return redirect(url_for("main.importar"))

        if not archivo.filename.endswith(".xlsx"):
            flash("El archivo debe ser formato .xlsx", "error")
            return redirect(url_for("main.importar"))

        rutaTemporal = os.path.join(get_data_path(), "temp_import.xlsx")
        archivo.save(rutaTemporal)

        try:
            datos = parsear_excel(rutaTemporal)
        except Exception as error:
            flash(f"Error al parsear el Excel: {str(error)}", "error")
            return redirect(url_for("main.importar"))
        finally:
            if os.path.exists(rutaTemporal):
                os.remove(rutaTemporal)

        session["datosImportacion"] = json.dumps(datos, default=str)
        session["idCarreraSeleccionada"] = request.form.get("idCarrera") or None

        dias = {1: "Lunes", 2: "Martes", 3: "Miercoles",
                4: "Jueves", 5: "Viernes", 6: "Sabado", 7: "Domingo"}

        totalComisiones = sum(len(m["comisiones"]) for m in datos["materias"])
        virtuales = sum(1 for m in datos["materias"] for c in m["comisiones"] if c["esVirtual"])

        conflictos = []

        return render_template("importar_preview.html",
                               datos=datos,
                               dias=dias,
                               totalComisiones=totalComisiones,
                               virtuales=virtuales,
                               conflictos=conflictos)

    return render_template("importar.html", carreras=carreras)


@bp.route("/importar/confirmar", methods=["POST"])
def confirmar_importacion():
    """Confirma la importacion y crea los registros en la base de datos.

    Crea Carrera, Periodo, Locaciones, Aulas, Materias y Asignaciones
    segun los datos parseados del Excel. No borra datos existentes.
    """
    datosJson = session.get("datosImportacion")
    if not datosJson:
        flash("No hay datos de importacion en sesion.", "error")
        return redirect(url_for("main.importar"))

    datos = json.loads(datosJson)
    idCarreraSeleccionada = session.get("idCarreraSeleccionada")

    carrera = None
    if idCarreraSeleccionada:
        carrera = Carrera.query.get(int(idCarreraSeleccionada))

    if not carrera and datos["carrera"]:
        carrera = Carrera.query.filter_by(nombre=datos["carrera"]).first()
        if not carrera:
            carrera = Carrera(nombre=datos["carrera"])
            db.session.add(carrera)
            db.session.flush()

    periodo = None
    if datos["periodo"]:
        periodo = Periodo.query.filter_by(nombre=datos["periodo"]["nombre"]).first()
        if not periodo:
            periodo = Periodo(
                nombre=datos["periodo"]["nombre"],
                anio=datos["periodo"]["anio"],
                cuatrimestre=datos["periodo"]["cuatrimestre"]
            )
            db.session.add(periodo)
            db.session.flush()

    materiasCreadas = 0
    comisionesCreadas = 0
    comisionesOmitidas = 0
    aulasCreadas = 0
    locacionesCreadas = 0

    for materiaData in datos["materias"]:
        materia = None
        if carrera and materiaData["codigoSiu"]:
            materia = Materia.query.filter_by(
                codigoSiu=materiaData["codigoSiu"],
                idCarrera=carrera.idCarrera
            ).first()

        if not materia:
            hashValor = hash(materiaData["codigoSiu"]) % 360 if materiaData["codigoSiu"] else 0
            colorHex = "hsl(%d, 65%%, 45%%)" % hashValor
            materia = Materia(
                codigoSiu=materiaData["codigoSiu"],
                nombre=materiaData["nombre"],
                idCarrera=carrera.idCarrera if carrera else None,
                regimen=materiaData["regimen"],
                esVirtual=any(c["esVirtual"] for c in materiaData["comisiones"]),
                anioPlan=materiaData["anioPlan"],
                color=colorHex
            )
            db.session.add(materia)
            db.session.flush()
            materiasCreadas += 1

        for comisionData in materiaData["comisiones"]:
            locacion = None
            if comisionData["locacion"]:
                locacion = Locacion.query.filter_by(nombre=comisionData["locacion"]).first()
                if not locacion:
                    locacion = Locacion(
                        nombre=comisionData["locacion"],
                        direccion=comisionData["locacion"]
                    )
                    db.session.add(locacion)
                    db.session.flush()
                    for dia in range(1, 6):
                        db.session.add(HorarioLocacion(
                            id_locacion=locacion.id_locacion,
                            dia_semana=dia,
                            hora_apertura="08:00",
                            hora_cierre="22:00"
                        ))
                    db.session.add(HorarioLocacion(
                        id_locacion=locacion.id_locacion,
                        dia_semana=6,
                        hora_apertura="08:00",
                        hora_cierre="14:00"
                    ))
                    db.session.flush()
                    locacionesCreadas += 1

            aula = None
            if comisionData["aula"] and locacion and not comisionData["esVirtual"]:
                aula = Aula.query.filter_by(
                    nombre=comisionData["aula"],
                    id_locacion=locacion.id_locacion
                ).first()
                if not aula:
                    aula = Aula(
                        nombre=comisionData["aula"],
                        id_locacion=locacion.id_locacion,
                        capacidad=30
                    )
                    db.session.add(aula)
                    db.session.flush()
                    aulasCreadas += 1

            fechaInicio = date.today()
            fechaFin = date.today()
            if periodo:
                fechaInicio = date(periodo.anio, (periodo.cuatrimestre - 1) * 6 + 1, 1)
                if periodo.cuatrimestre == 1:
                    fechaFin = date(periodo.anio, 6, 30)
                else:
                    fechaFin = date(periodo.anio, 12, 31)

            asignacionExistente = Asignacion.query.filter_by(
                idMateria=materia.idMateria,
                idPeriodo=periodo.idPeriodo if periodo else None,
                dia_semana=comisionData["dia"],
                hora_inicio=comisionData["horaInicio"],
                hora_fin=comisionData["horaFin"],
                tipoComision=comisionData["tipo"],
                id_aula=aula.id_aula if aula else None
            ).first()

            if asignacionExistente:
                comisionesOmitidas += 1
                continue

            asignacion = Asignacion(
                id_aula=aula.id_aula if aula else None,
                tipo_uso="grado",
                materia_codigo=materiaData["codigoSiu"],
                docente_responsable=comisionData["docente"],
                dia_semana=comisionData["dia"],
                hora_inicio=comisionData["horaInicio"],
                hora_fin=comisionData["horaFin"],
                fecha_inicio=fechaInicio,
                fecha_fin=fechaFin,
                cantidad_asistentes=comisionData["cupo"] or 30,
                virtualizada=comisionData["esVirtual"],
                idCarrera=carrera.idCarrera if carrera else None,
                idMateria=materia.idMateria,
                idPeriodo=periodo.idPeriodo if periodo else None,
                tipoComision=comisionData["tipo"],
                cupo=comisionData["cupo"],
                auxiliar=comisionData["auxiliar"],
                promociona=comisionData["promociona"]
            )
            db.session.add(asignacion)
            comisionesCreadas += 1

    db.session.commit()

    session.pop("datosImportacion", None)
    session.pop("idCarreraSeleccionada", None)

    resumen = f"Importacion completada: {materiasCreadas} materias, {comisionesCreadas} comisiones"
    if comisionesOmitidas > 0:
        resumen += f", {comisionesOmitidas} comisiones omitidas (duplicadas)"
    if aulasCreadas > 0:
        resumen += f", {aulasCreadas} aulas nuevas"
    if locacionesCreadas > 0:
        resumen += f", {locacionesCreadas} locaciones nuevas"

    flash(resumen, "success")
    return redirect(url_for("main.asignaciones"))



@bp.route("/conflictos")
def conflictos():
    """Muestra todos los conflictos horarios del periodo seleccionado."""
    from models.database import Periodo

    filtroPeriodo = request.args.get("periodo", type=int)
    periodos = Periodo.query.order_by(Periodo.anio.desc(), Periodo.cuatrimestre).all()

    dias = {1: "Lunes", 2: "Martes", 3: "Miercoles",
            4: "Jueves", 5: "Viernes", 6: "Sabado", 7: "Domingo"}

    listaConflictos = []
    alternativas = {}

    if filtroPeriodo:
        listaConflictos = detectar_conflictos_periodo(filtroPeriodo)
    else:
        for periodo in periodos:
            listaConflictos.extend(detectar_conflictos_periodo(periodo.idPeriodo))

    for conflicto in listaConflictos:
        idA = conflicto["asignacionA"].id_asignacion
        idB = conflicto["asignacionB"].id_asignacion
        if idA not in alternativas:
            alternativas[idA] = obtener_alternativas_conflicto(idA)
        if idB not in alternativas:
            alternativas[idB] = obtener_alternativas_conflicto(idB)

    return render_template("conflictos.html",
                           conflictos=listaConflictos,
                           periodos=periodos,
                           filtroPeriodo=filtroPeriodo,
                           dias=dias,
                           alternativas=alternativas)


@bp.route("/asignaciones/<int:id>/reasignar", methods=["POST"])
def reasignar(id):
    """Reasigna una asignacion a un aula diferente."""
    asignacion = Asignacion.query.get_or_404(id)
    idAulaNueva = request.form.get("id_aula_nueva")

    if not idAulaNueva:
        flash("Debes seleccionar un aula alternativa.", "error")
        return redirect(url_for("main.conflictos"))

    idAulaNueva = int(idAulaNueva)

    resultado = validar_asignacion(
        idAulaNueva,
        asignacion.dia_semana,
        asignacion.hora_inicio,
        asignacion.hora_fin,
        asignacion.cantidad_asistentes,
        excluir_id=id
    )

    if not resultado["valido"]:
        for error in resultado["errores"]:
            flash(error, "error")
        return redirect(url_for("main.conflictos"))

    asignacion.id_aula = idAulaNueva
    db.session.commit()

    for advertencia in resultado["advertencias"]:
        flash(advertencia, "warning")

    flash(f"Asignacion reasignada a {asignacion.aula.nombre}.", "success")
    return redirect(url_for("main.conflictos"))



@bp.route("/reportes")
def reportes():
    """Muestra la pagina de gestion de reportes."""
    from models.database import Periodo

    periodos = Periodo.query.order_by(Periodo.anio.desc(), Periodo.cuatrimestre).all()
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    listaReportes = Reporte.query.order_by(Reporte.fechaGeneracion.desc()).all()

    return render_template("reportes.html",
                           periodos=periodos,
                           locaciones=locaciones,
                           reportes=listaReportes)


@bp.route("/reportes/generar", methods=["POST"])
def generar_reporte():
    """Genera un reporte Excel con las locaciones seleccionadas."""
    from models.database import Periodo

    idPeriodo = request.form.get("idPeriodo", type=int)
    idsLocaciones = request.form.getlist("locaciones")

    if not idPeriodo:
        flash("Debes seleccionar un periodo.", "error")
        return redirect(url_for("main.reportes"))

    if not idsLocaciones:
        flash("Debes seleccionar al menos una locacion.", "error")
        return redirect(url_for("main.reportes"))

    idsLocacionesInt = [int(idLoc) for idLoc in idsLocaciones]
    directorioBase = get_data_path()

    if len(idsLocacionesInt) == 1:
        resultado = generar_reporte_excel(idPeriodo, idsLocacionesInt[0], directorioBase)
    else:
        resultado = generar_reporte_completo(idPeriodo, idsLocacionesInt, directorioBase)

    if not resultado:
        flash("No hay datos para generar el reporte con los filtros seleccionados.", "warning")
        return redirect(url_for("main.reportes"))

    flash(f"Reporte generado: {resultado['totalFilas']} filas.", "success")
    return redirect(url_for("main.reportes"))


@bp.route("/reportes/<int:id>/descargar")
def descargar_reporte(id):
    """Descarga un reporte Excel generado."""
    from flask import send_file

    reporte = Reporte.query.get_or_404(id)

    if not os.path.exists(reporte.rutaArchivo):
        flash("El archivo del reporte no existe.", "error")
        return redirect(url_for("main.reportes"))

    return send_file(
        reporte.rutaArchivo,
        as_attachment=True,
        download_name=os.path.basename(reporte.rutaArchivo)
    )


@bp.route("/calendario")
def calendario():
    """Muestra el calendario mensual interactivo de asignaciones.
    
    Utiliza FullCalendar.js para visualizar todas las asignaciones en vista
    mensual o semanal. Permite filtrar por locacion y periodo academico.
    
    Returns:
        Renderiza template calendario.html con filtros de locacion y periodo.
    """
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    periodos = Periodo.query.order_by(Periodo.anio.desc(), Periodo.cuatrimestre).all()
    
    filtroLocacion = request.args.get("locacion", type=int)
    filtroPeriodo = request.args.get("periodo", type=int)
    
    return render_template("calendario.html",
                           locaciones=locaciones,
                           periodos=periodos,
                           filtroLocacion=filtroLocacion,
                           filtroPeriodo=filtroPeriodo)


@bp.route("/api/asignaciones/json")
def api_asignaciones_json():
    """API que retorna asignaciones en formato JSON para FullCalendar.
    
    Genera eventos para cada ocurrencia semanal de las asignaciones dentro
    del rango de fechas (fecha_inicio a fecha_fin). Cada evento incluye
    informacion completa de la asignacion en extendedProps.
    
    Query params:
        locacion: ID de locacion para filtrar (opcional).
        periodo: ID de periodo para filtrar (opcional).
    
    Returns:
        JSON: Lista de eventos con formato FullCalendar, cada uno con:
            - id: ID de la asignacion
            - title: Texto mostrado en el evento
            - start/end: Fechas ISO con hora
            - backgroundColor/borderColor: Color segun tipo_uso
            - extendedProps: Datos completos (materia, aula, docente, etc.)
    """
    filtroLocacion = request.args.get("locacion", type=int)
    filtroPeriodo = request.args.get("periodo", type=int)
    
    query = Asignacion.query.filter_by(virtualizada=False)
    
    if filtroLocacion:
        query = query.join(Aula).filter(Aula.id_locacion == filtroLocacion)
    
    if filtroPeriodo:
        query = query.filter(Asignacion.idPeriodo == filtroPeriodo)
    
    asignaciones = query.all()
    
    eventos = []
    errores = []
    conflictos = []
    
    for asignacion in asignaciones:
        if not asignacion.aula:
            continue
        
        if asignacion.dia_semana < 1 or asignacion.dia_semana > 7:
            errores.append({
                "tipo": "dia_invalido",
                "mensaje": f"Asignación {asignacion.id_asignacion}: día de semana inválido ({asignacion.dia_semana})",
                "asignacion_id": asignacion.id_asignacion
            })
            continue
        
        if asignacion.fecha_inicio > asignacion.fecha_fin:
            errores.append({
                "tipo": "fecha_invalida",
                "mensaje": f"Asignación {asignacion.id_asignacion}: fecha inicio es posterior a fecha fin",
                "asignacion_id": asignacion.id_asignacion
            })
            continue
        
        materia = Materia.query.get(asignacion.idMateria) if asignacion.idMateria else None
        materiaNombre = materia.nombre if materia else (asignacion.materia_codigo or "Sin materia")

        if materia and materia.color:
            color = materia.color
        elif asignacion.materia_codigo:
            hashValor = hash(asignacion.materia_codigo) % 360
            color = f"hsl({hashValor}, 65%, 45%)"
        else:
            colorMap = {"grado": "#1976d2", "posgrado": "#6a1b9a", "evento": "#2e7d32"}
            color = colorMap.get(asignacion.tipo_uso, "#555")
        
        fechaBase = asignacion.fecha_inicio
        if not fechaBase:
            continue
        
        diasHastaDiaSemana = (asignacion.dia_semana - fechaBase.weekday() - 1) % 7
        primeraFecha = fechaBase + timedelta(days=diasHastaDiaSemana)
        
        fechaActual = primeraFecha
        while fechaActual <= asignacion.fecha_fin:
            horaInicio = asignacion.hora_inicio.split(":")
            horaFin = asignacion.hora_fin.split(":")
            
            start = datetime.combine(fechaActual, datetime.min.time()).replace(
                hour=int(horaInicio[0]),
                minute=int(horaInicio[1]),
                second=0
            )
            end = datetime.combine(fechaActual, datetime.min.time()).replace(
                hour=int(horaFin[0]),
                minute=int(horaFin[1]),
                second=0
            )

            eventos.append({
                "id": asignacion.id_asignacion,
                "title": f"{materiaNombre} - {asignacion.aula.nombre} ({asignacion.hora_inicio}-{asignacion.hora_fin})",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "backgroundColor": color,
                "borderColor": color,
                "extendedProps": {
                    "materia": materiaNombre,
                    "codigo": asignacion.materia_codigo or "",
                    "aula": asignacion.aula.nombre,
                    "locacion": asignacion.aula.locacion.nombre if asignacion.aula.locacion else "",
                    "docente": asignacion.docente_responsable or "",
                    "auxiliar": asignacion.auxiliar or "",
                    "capacidad": asignacion.aula.capacidad,
                    "asistentes": asignacion.cantidad_asistentes,
                    "tipo_uso": asignacion.tipo_uso,
                    "tipoComision": asignacion.tipoComision or "",
                    "cupo": asignacion.cupo or "",
                    "promociona": asignacion.promociona or "",
                    "prioridad_secretaria": asignacion.prioridad_secretaria,
                    "editUrl": url_for("main.editar_asignacion", id=asignacion.id_asignacion),
                    "idMateria": asignacion.idMateria,
                    "color": color
                }
            })
            
            fechaActual += timedelta(days=7)
    
    eventosPorAulaDia = {}
    for evento in eventos:
        clave = (evento["extendedProps"]["aula"], evento["start"][:10])
        if clave not in eventosPorAulaDia:
            eventosPorAulaDia[clave] = []
        eventosPorAulaDia[clave].append(evento)

    paresConflicto = set()
    for (aula, fecha), eventosDia in eventosPorAulaDia.items():
        for i in range(len(eventosDia)):
            for j in range(i + 1, len(eventosDia)):
                e1 = eventosDia[i]
                e2 = eventosDia[j]

                if e1["start"] < e2["end"] and e2["start"] < e1["end"]:
                    par = (min(e1["id"], e2["id"]), max(e1["id"], e2["id"]))
                    if par in paresConflicto:
                        continue
                    paresConflicto.add(par)

                    if (e1["extendedProps"]["codigo"] == e2["extendedProps"]["codigo"] and
                        e1["start"][11:16] == e2["start"][11:16] and
                        e1["end"][11:16] == e2["end"][11:16] and
                        e1["extendedProps"]["codigo"]):
                        continue

                    conflictos.append({
                        "aula": aula,
                        "fecha": fecha,
                        "materia1": e1["extendedProps"]["materia"],
                        "horario1": f"{e1['start'][11:16]}-{e1['end'][11:16]}",
                        "materia2": e2["extendedProps"]["materia"],
                        "horario2": f"{e2['start'][11:16]}-{e2['end'][11:16]}",
                        "mensaje": f"Conflicto en {aula}: {e1['extendedProps']['materia']} ({e1['start'][11:16]}-{e1['end'][11:16]}) se superpone con {e2['extendedProps']['materia']} ({e2['start'][11:16]}-{e2['end'][11:16]})"
                    })
    
    return jsonify({
        "eventos": eventos,
        "errores": errores,
        "conflictos": conflictos
    })


@bp.route("/api/materia/<int:id>/color", methods=["POST"])
def actualizar_color_materia(id):
    """Actualiza el color de una materia para visualizacion en calendario."""
    materia = Materia.query.get_or_404(id)
    data = request.get_json()

    if not data or "color" not in data:
        return jsonify({"ok": False, "mensaje": "Color no proporcionado"}), 400

    color = data["color"].strip()
    if not color.startswith("#") or len(color) != 7:
        return jsonify({"ok": False, "mensaje": "Formato de color inválido"}), 400

    materia.color = color
    db.session.commit()

    return jsonify({"ok": True, "color": color})
