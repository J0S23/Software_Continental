from base_de_datos import SessionLocal
from Modulos.Servicio import Servicio
from Servicio.reglas_correctivos import CAMPOS_FECHA_CASO, validar_fechas_caso


class ServicioRepositorio:
    """CRUD de servicios (mantenimientos/prestaciones) ofrecidos a un cliente/equipo."""

    @staticmethod
    def agregar(cliente_id, nombre_servicio, equipo_id=None, descripcion="", precio=0,
                descripcion_mantenimiento="", repuestos_incluidos="No", toner_incluido="No",
                toner_respaldo_sitio="No", equipo_respaldo_incluido="No", estado="Activo",
                contrato_id=None, fecha_solicitud=None, falla_reportada=None, prioridad=None,
                fecha_atencion=None, fecha_solucion=None, diagnostico=None,
                costo_repuestos=0, costo_mano_obra=0, costo_desplazamiento=0,
                requiere_respaldo="No", estado_caso=None, sesion=None):
        # Paso 17: fecha y hora de solicitud <= atencion <= solucion.
        fechas = validar_fechas_caso({
            "fecha_solicitud": fecha_solicitud, "fecha_atencion": fecha_atencion, "fecha_solucion": fecha_solucion,
        })
        fecha_atencion = fechas["fecha_atencion"]
        db = sesion if sesion is not None else SessionLocal()
        try:
            nuevo_servicio = Servicio(
                cliente_id=cliente_id,
                equipo_id=equipo_id,
                nombre_servicio=nombre_servicio,
                descripcion=descripcion,
                precio=precio,
                descripcion_mantenimiento=descripcion_mantenimiento,
                repuestos_incluidos=repuestos_incluidos,
                toner_incluido=toner_incluido,
                toner_respaldo_sitio=toner_respaldo_sitio,
                equipo_respaldo_incluido=equipo_respaldo_incluido,
                estado=estado,
                contrato_id=contrato_id,
                fecha_solicitud=fecha_solicitud,
                falla_reportada=falla_reportada,
                prioridad=prioridad,
                fecha_atencion=fecha_atencion,
                fecha_solucion=fecha_solucion,
                diagnostico=diagnostico,
                costo_repuestos=costo_repuestos,
                costo_mano_obra=costo_mano_obra,
                costo_desplazamiento=costo_desplazamiento,
                requiere_respaldo=requiere_respaldo,
                estado_caso=estado_caso,
            )
            db.add(nuevo_servicio)
            if sesion is None:
                db.commit()
                db.refresh(nuevo_servicio)
            else:
                db.flush()
            return nuevo_servicio
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(Servicio).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(servicio_id):
        db = SessionLocal()
        try:
            return db.query(Servicio).filter(Servicio.id == servicio_id).first()
        finally:
            db.close()

    @staticmethod
    def actualizar(servicio_id, sesion=None, **campos):
        """No existia en el Modulos/Servicio.py original -- se agrega por
        el mismo motivo que en CambiosRetiro/EquiposRespaldo: para que
        servicios_datos.actualizar_registro (PUT del CRUD generico) no
        caiga al fallback de sesion.get(modelo, ...) con un repositorio."""
        db = sesion if sesion is not None else SessionLocal()
        try:
            servicio = db.query(Servicio).filter(Servicio.id == servicio_id).first()
            if not servicio:
                return None
            if set(CAMPOS_FECHA_CASO) & set(campos):
                # Se valida con las fechas FINALES (lo nuevo encima de lo guardado).
                fechas = validar_fechas_caso({
                    **{c: getattr(servicio, c) for c in CAMPOS_FECHA_CASO},
                    **{c: v for c, v in campos.items() if c in CAMPOS_FECHA_CASO},
                })
                if fechas["fecha_atencion"] != campos.get("fecha_atencion", servicio.fecha_atencion):
                    campos["fecha_atencion"] = fechas["fecha_atencion"]
            for nombre_campo, valor in campos.items():
                setattr(servicio, nombre_campo, valor)
            if sesion is None:
                db.commit()
                db.refresh(servicio)
            else:
                db.flush()
            return servicio
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(servicio_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            servicio = db.query(Servicio).filter(Servicio.id == servicio_id).first()
            if servicio:
                db.delete(servicio)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()