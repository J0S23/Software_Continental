from datetime import datetime, timedelta

from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Equipos import Equipos
from Modulos.EquiposRespaldo import EquipoRespaldo
from Persistencia.EquiposRepositorio import EquiposRepositorio
from Persistencia.HistorialRepositorio import HistorialRepositorio
from Servicio import costos_estandar
from Servicio.costos_automaticos import ORIGEN_RESPALDO, borrar, sincronizar_respaldo

DIAS_MES = 30


class EquiposRespaldoRepositorio:
    """Asignaciones temporales de equipo de respaldo mientras el principal
    esta en reparacion. agregar()/finalizar() sincronizan el estado de ambos
    equipos en EquiposRepositorio (mismo patron que ContratoEquipoRepositorio).

    Paso 20: si no se digita el costo, se estima con la depreciacion mensual
    del equipo de respaldo (la suya o el estandar de la seccion 11.3)
    prorrateada por los dias de uso, y el costo queda en Costos."""

    @staticmethod
    def _estimar_costo(db, asignacion):
        """Depreciacion mensual del equipo de respaldo x dias de uso / 30. Los
        dias van de la instalacion al retiro real; si no hay, al estimado; si
        tampoco, se toma un mes."""
        equipo = db.query(Equipos).filter(Equipos.id == asignacion.equipo_respaldo_id).first()
        mensual = costos_estandar.depreciacion_mensual(equipo, costos_estandar.valores(db))
        inicio = asignacion.fecha_instalacion or datetime.utcnow()
        fin = asignacion.fecha_real_retiro or asignacion.fecha_estimada_retiro or (inicio + timedelta(days=DIAS_MES))
        dias = max((fin - inicio).days, 1)
        return round(mensual * dias / DIAS_MES, 2)

    @staticmethod
    def _asignacion_activa_de(db, equipo_id):
        """Asignacion de respaldo activa donde equipo_id participa, como
        principal o como respaldo. Evita dobles asignaciones y bloquea
        cambios/retiros mientras el equipo esta en un proceso sin cerrar."""
        return (
            db.query(EquipoRespaldo)
            .filter(
                EquipoRespaldo.estado_asignacion == "activo",
                (EquipoRespaldo.equipo_principal_id == equipo_id)
                | (EquipoRespaldo.equipo_respaldo_id == equipo_id),
            )
            .first()
        )

    @staticmethod
    def agregar(
        cliente_id, equipo_principal_id, equipo_respaldo_id, motivo, tecnico_responsable,
        contrato_id=None, contador_inicial_respaldo=None, fecha_estimada_retiro=None,
        costo_asociado=None, observaciones="", actualizar_estado_equipo=True, sesion=None,
    ):
        if (costo_asociado or 0) < 0:
            raise ErrorDeNegocio("El costo asociado no puede ser negativo.")
        db = sesion if sesion is not None else SessionLocal()
        try:
            # Los dos equipos bloqueados (siempre en el mismo orden, para que dos
            # peticiones no se esperen entre si): sin esto se prestaba dos veces.
            db.query(Equipos.id).filter(Equipos.id.in_([equipo_principal_id, equipo_respaldo_id])).order_by(
                Equipos.id).with_for_update().all()
            ya_respaldado = EquiposRespaldoRepositorio._asignacion_activa_de(db, equipo_principal_id)
            if ya_respaldado:
                raise ErrorDeNegocio(
                    f"El equipo {equipo_principal_id} ya tiene una asignacion de respaldo "
                    f"activa (id {ya_respaldado.id})."
                )

            respaldo_ocupado = EquiposRespaldoRepositorio._asignacion_activa_de(db, equipo_respaldo_id)
            if respaldo_ocupado:
                raise ErrorDeNegocio(
                    f"El equipo {equipo_respaldo_id} ya esta participando en otra asignacion "
                    f"de respaldo activa (id {respaldo_ocupado.id})."
                )

            equipo_respaldo_obj = EquiposRepositorio.obtener_por_id(equipo_respaldo_id)
            estado_actual = (equipo_respaldo_obj.estado_equipo or "").strip().lower() if equipo_respaldo_obj else ""
            if equipo_respaldo_obj and estado_actual not in ("de_respaldo", "disponible"):
                raise ErrorDeNegocio(
                    f"El equipo {equipo_respaldo_id} esta en estado '{equipo_respaldo_obj.estado_equipo}' "
                    "y no puede usarse como respaldo."
                )

            nueva_asignacion = EquipoRespaldo(
                cliente_id=cliente_id, contrato_id=contrato_id,
                equipo_principal_id=equipo_principal_id, equipo_respaldo_id=equipo_respaldo_id,
                motivo=motivo, tecnico_responsable=tecnico_responsable,
                contador_inicial_respaldo=contador_inicial_respaldo,
                fecha_estimada_retiro=fecha_estimada_retiro, costo_asociado=costo_asociado or 0,
                costo_estimado=costo_asociado is None,
                observaciones=observaciones, estado_asignacion="activo",
                fecha_instalacion=datetime.utcnow(),
            )
            db.add(nueva_asignacion)
            db.flush()
            if nueva_asignacion.costo_estimado:
                nueva_asignacion.costo_asociado = EquiposRespaldoRepositorio._estimar_costo(db, nueva_asignacion)
            sincronizar_respaldo(db, nueva_asignacion)
            if sesion is None:
                db.commit()
                db.refresh(nueva_asignacion)
        except Exception:
            if sesion is None:
                db.rollback()
            raise
        finally:
            if sesion is None:
                db.close()

        if actualizar_estado_equipo:
            EquiposRepositorio.actualizar(equipo_respaldo_id, estado_equipo="instalado", sesion=sesion)
            EquiposRepositorio.actualizar(equipo_principal_id, estado_equipo="en_reparacion", sesion=sesion)

        return nueva_asignacion

    @staticmethod
    def finalizar(asignacion_id, contador_final_respaldo=None, actualizar_estado_equipo=True,
                  estado_equipo_principal=None, estado_respaldo_retiro=None, usuario_id=None):
        """Cierra la asignacion cuando el respaldo se retira. No borra el
        registro (se conserva historial), solo se marca como devuelto.

        El respaldo vuelve a "de_respaldo". El principal vuelve a "instalado"
        solo si quedo operativo (o no se dijo como quedo); si sigue danado se
        queda "en_reparacion". Todo en una sola transaccion."""
        db = SessionLocal()
        try:
            asignacion = db.query(EquipoRespaldo).filter(EquipoRespaldo.id == asignacion_id).first()
            if not asignacion:
                return None
            if asignacion.estado_asignacion == "devuelto":
                raise ErrorDeNegocio(f"La asignacion de respaldo {asignacion_id} ya fue devuelta.")
            if (contador_final_respaldo is not None
                    and contador_final_respaldo < (asignacion.contador_inicial_respaldo or 0)):
                raise ErrorDeNegocio(
                    f"El contador final ({contador_final_respaldo}) no puede ser menor que el inicial "
                    f"({asignacion.contador_inicial_respaldo})."
                )

            asignacion.estado_asignacion = "devuelto"
            asignacion.estado_equipo_principal = estado_equipo_principal
            asignacion.estado_respaldo_retiro = estado_respaldo_retiro
            asignacion.fecha_real_retiro = datetime.utcnow()
            if contador_final_respaldo is not None:
                asignacion.contador_final_respaldo = contador_final_respaldo
            if asignacion.costo_estimado:
                asignacion.costo_asociado = EquiposRespaldoRepositorio._estimar_costo(db, asignacion)
            sincronizar_respaldo(db, asignacion)

            if actualizar_estado_equipo:
                operativo = estado_equipo_principal in (None, "operativo", "operativo_con_observaciones")
                EquiposRepositorio.actualizar(asignacion.equipo_respaldo_id, estado_equipo="de_respaldo", sesion=db)
                EquiposRepositorio.actualizar(
                    asignacion.equipo_principal_id,
                    estado_equipo="instalado" if operativo else "en_reparacion", sesion=db,
                )
            if usuario_id is not None:
                HistorialRepositorio.registrar(
                    "equipos_respaldo", asignacion.id, "finalizar", usuario_id, campo="estado_asignacion",
                    valor_anterior="activo", valor_nuevo="devuelto", sesion=db,
                )
            db.commit()
            db.refresh(asignacion)
            return asignacion
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(EquipoRespaldo).all()
        finally:
            db.close()

    @staticmethod
    def obtener_activas():
        db = SessionLocal()
        try:
            return db.query(EquipoRespaldo).filter(EquipoRespaldo.estado_asignacion == "activo").all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(asignacion_id):
        db = SessionLocal()
        try:
            return db.query(EquipoRespaldo).filter(EquipoRespaldo.id == asignacion_id).first()
        finally:
            db.close()

    @staticmethod
    def actualizar(asignacion_id, sesion=None, **campos):
        """No existia en el Modulos/EquiposRespaldo.py original -- 'finalizar'
        es la operacion de negocio especifica para cerrar una asignacion
        (y sigue siendo el camino recomendado para eso). Este 'actualizar'
        generico es solo para que el CRUD generico del frontend
        (servicios_datos.py) tenga a donde caer si llega un PUT."""
        db = sesion if sesion is not None else SessionLocal()
        try:
            asignacion = db.query(EquipoRespaldo).filter(EquipoRespaldo.id == asignacion_id).first()
            if not asignacion:
                return None
            if (campos.get("costo_asociado") or 0) < 0:
                raise ErrorDeNegocio("El costo asociado no puede ser negativo.")
            if "costo_asociado" in campos and campos["costo_asociado"] != asignacion.costo_asociado:
                asignacion.costo_estimado = False  # lo digitaron: ya no se recalcula
            for nombre_campo, valor in campos.items():
                setattr(asignacion, nombre_campo, valor)
            db.flush()
            if asignacion.costo_estimado:
                asignacion.costo_asociado = EquiposRespaldoRepositorio._estimar_costo(db, asignacion)
            sincronizar_respaldo(db, asignacion)
            if sesion is None:
                db.commit()
                db.refresh(asignacion)
            return asignacion
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(asignacion_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            asignacion = db.query(EquipoRespaldo).filter(EquipoRespaldo.id == asignacion_id).first()
            if asignacion:
                borrar(db, ORIGEN_RESPALDO, asignacion.id)
                db.delete(asignacion)
                if sesion is None:
                    db.commit()
                else:
                    db.flush()
                return True
            return False
        finally:
            if sesion is None:
                db.close()