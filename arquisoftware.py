"""
=========================================================
SIMULADOR DE ARQUITECTURA: LOGÍSTICA DE ÚLTIMA MILLA (DDD)
=========================================================
Este script unifica todos los módulos (domain, application) 
para demostrar la interacción de los Bounded Contexts.
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional, List
from abc import ABC, abstractmethod

# ==========================================
# 1. MÓDULO: domain.pedido (Core Domain / Ventas)
# ==========================================

class EstadoPedido(Enum):
    CREADO = "Creado"
    VALIDADO = "Validado"
    PENDIENTE_ASIGNACION = "Pendiente de asignación"
    ASIGNADO = "Asignado"
    EN_RUTA = "En ruta"
    INTENTO_FALLIDO = "Intento fallido"
    REPROGRAMADO = "Reprogramado"
    ENTREGADO = "Entregado"
    CANCELADO = "Cancelado"

# --- VALUE OBJECTS ---
@dataclass(frozen=True)
class Origen:
    id_punto_origen: str
    direccion_retiro: str
    es_interpretable: bool = True

    def __post_init__(self):
        if not self.id_punto_origen or not self.direccion_retiro:
            raise ValueError("El origen debe contener ID y dirección de retiro.")

@dataclass(frozen=True)
class Destino:
    direccion_valida: str
    nombre_destinatario: str
    medio_contacto: str
    es_interpretable: bool = True

    def __post_init__(self):
        if not self.direccion_valida or not self.nombre_destinatario:
            raise ValueError("El destino debe contener dirección y destinatario válidos.")

@dataclass(frozen=True)
class DetallesEntrega:
    tipo: str 
    ventana_tiempo: Optional[str] = None

@dataclass(frozen=True)
class DetallesLogistica:
    tipo_carga: str
    peso_estimado: float

    def __post_init__(self):
        if self.peso_estimado <= 0:
            raise ValueError("El peso estimado debe ser mayor a 0.")

# --- AGGREGATE ROOT ---
class Pedido:
    def __init__(self, id_pedido: str, canal_origen: str, origen: Origen, 
                 destino: Destino, entrega: DetallesEntrega, logistica: DetallesLogistica):
        self.id = id_pedido
        self.canal_origen = canal_origen
        self.origen = origen
        self.destino = destino
        self.entrega = entrega
        self.logistica = logistica
        self.estado = EstadoPedido.CREADO
        self.es_sub_entrega = False

    def _verificar_ciclo_activo(self):
        if self.estado in [EstadoPedido.ENTREGADO, EstadoPedido.CANCELADO]:
            raise ValueError(f"Operación denegada: El pedido ya finalizó su flujo ({self.estado.value}).")

    def validar(self, condiciones_operativas_ok: bool = True):
        self._verificar_ciclo_activo()
        if not (self.origen.es_interpretable and self.destino.es_interpretable):
            raise ValueError("Dirección no interpretable. No puede validarse.")
        if not condiciones_operativas_ok:
            raise ValueError("Condiciones operativas impiden validación.")
        self.estado = EstadoPedido.VALIDADO

    def marcar_pendiente_asignacion(self):
        self._verificar_ciclo_activo()
        self.estado = EstadoPedido.PENDIENTE_ASIGNACION

    def marcar_como_asignado(self):
        self._verificar_ciclo_activo()
        if self.estado not in [EstadoPedido.VALIDADO, EstadoPedido.PENDIENTE_ASIGNACION, EstadoPedido.REPROGRAMADO]:
            raise ValueError("El pedido no cumple las condiciones para ser asignado.")
        self.estado = EstadoPedido.ASIGNADO

    def iniciar_ruta(self):
        self._verificar_ciclo_activo()
        if self.estado != EstadoPedido.ASIGNADO:
            raise ValueError("El pedido debe estar asignado antes de pasar a 'En ruta'.")
        self.estado = EstadoPedido.EN_RUTA

    def reportar_intento_fallido(self):
        self._verificar_ciclo_activo()
        self.estado = EstadoPedido.INTENTO_FALLIDO

    def reprogramar(self):
        self._verificar_ciclo_activo()
        self.estado = EstadoPedido.REPROGRAMADO

    def marcar_entregado(self):
        self._verificar_ciclo_activo()
        if self.estado != EstadoPedido.EN_RUTA:
            raise ValueError("El pedido debe estar 'En ruta' para ser entregado.")
        self.estado = EstadoPedido.ENTREGADO

# --- PATRÓN BUILDER ---
class PedidoBuilder:
    def __init__(self):
        self._id_pedido = None
        self._canal_origen = None
        self._origen_args = {}
        self._destino_args = {}
        self._entrega_args = {}
        self._logistica_args = {}

    def set_identificacion(self, id_pedido: str, canal_origen: str):
        self._id_pedido = id_pedido
        self._canal_origen = canal_origen
        return self

    def set_origen(self, id_punto: str, direccion: str):
        self._origen_args = {"id_punto_origen": id_punto, "direccion_retiro": direccion}
        return self

    def set_destino(self, direccion: str, destinatario: str, contacto: str):
        self._destino_args = {"direccion_valida": direccion, "nombre_destinatario": destinatario, "medio_contacto": contacto}
        return self

    def set_entrega(self, tipo: str, ventana_tiempo: str = None):
        self._entrega_args = {"tipo": tipo, "ventana_tiempo": ventana_tiempo}
        return self

    def set_logistica(self, tipo_carga: str, peso_estimado: float):
        self._logistica_args = {"tipo_carga": tipo_carga, "peso_estimado": peso_estimado}
        return self

    def build(self) -> Pedido:
        origen_vo = Origen(**self._origen_args)
        destino_vo = Destino(**self._destino_args)
        entrega_vo = DetallesEntrega(**self._entrega_args)
        logistica_vo = DetallesLogistica(**self._logistica_args)

        return Pedido(self._id_pedido, self._canal_origen, origen_vo, destino_vo, entrega_vo, logistica_vo)


# ==========================================
# 2. MÓDULO: domain.repartidor (Core Domain)
# ==========================================

class Repartidor:
    def __init__(self, id_repartidor: str, capacidad_maxima: float):
        self.id = id_repartidor
        self.capacidad_maxima = capacidad_maxima
        self.carga_actual = 0.0
        self.disponible = True
        self.pedidos_asignados = []

    def puede_recibir_pedido(self, peso_pedido: float) -> bool:
        if not self.disponible:
            return False
        return (self.carga_actual + peso_pedido) <= self.capacidad_maxima

    def acoplar_pedido(self, pedido: Pedido):
        peso = pedido.logistica.peso_estimado
        if not self.puede_recibir_pedido(peso):
            raise ValueError(f"Asignación rechazada: El repartidor {self.id} supera su capacidad.")
        self.carga_actual += peso
        self.pedidos_asignados.append(pedido)

    def liberar_pedido(self, pedido: Pedido):
        if pedido in self.pedidos_asignados:
            self.carga_actual = max(0.0, self.carga_actual - pedido.logistica.peso_estimado)
            self.pedidos_asignados.remove(pedido)

# --- PATRÓN SINGLETON ---
class RepartidorRepository:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RepartidorRepository, cls).__new__(cls)
            cls._instance.repartidores = []
        return cls._instance

    def registrar_repartidor(self, repartidor: Repartidor):
        self.repartidores.append(repartidor)

    def buscar_disponible_para_peso(self, peso: float) -> Repartidor:
        return next((r for r in self.repartidores if r.puede_recibir_pedido(peso)), None)


# ==========================================
# 3. MÓDULO: application.despacho (Core Domain)
# ==========================================

class AsignacionService:
    # DIP: Inversión de Dependencias
    def __init__(self, repo_repartidores: RepartidorRepository):
        self.repo = repo_repartidores

    def ejecutar_asignacion_automatica(self, pedido: Pedido) -> bool:
        peso = pedido.logistica.peso_estimado
        repartidor_adecuado = self.repo.buscar_disponible_para_peso(peso)

        if repartidor_adecuado:
            pedido.marcar_como_asignado() 
            repartidor_adecuado.acoplar_pedido(pedido)
            return True
        return False


# ==========================================
# 4. MÓDULO: domain.incidencia (Support Context)
# ==========================================

class EstadoIncidencia(Enum):
    ABIERTA = "Abierta"
    EN_ANALISIS = "En análisis"
    RESUELTA = "Resuelta"

class Incidencia(ABC):
    def __init__(self, id_caso: str, pedido: Pedido):
        if not pedido:
            raise ValueError("Toda incidencia debe estar asociada a un pedido.")
        self.id_caso = id_caso
        self.pedido = pedido
        self.estado = EstadoIncidencia.ABIERTA
        self.resolucion = None

    @abstractmethod
    def procesar(self):
        pass

    def resolver(self, detalle_resolucion: str, accion_compensatoria: callable = None):
        if not detalle_resolucion.strip():
            raise ValueError("Una incidencia no puede cerrarse sin resolución.")
        self.resolucion = detalle_resolucion
        if accion_compensatoria:
            accion_compensatoria(self.pedido)
        self.estado = EstadoIncidencia.RESUELTA

class IncidenciaReclamo(Incidencia):
    def __init__(self, id_caso: str, pedido: Pedido, id_cliente: str, motivo: str):
        super().__init__(id_caso, pedido)
        if not id_cliente.strip():
            raise PermissionError("Solo el cliente final puede generar un reclamo.")
        self.id_cliente = id_cliente
        self.motivo = motivo

    def procesar(self):
        print(f"[{self.id_caso}] Analizando reclamo de cliente {self.id_cliente} por: {self.motivo}")
        self.estado = EstadoIncidencia.EN_ANALISIS

# --- PATRÓN FACTORY METHOD ---
class IncidenciaFactory:
    @staticmethod
    def crear_incidencia(tipo: str, id_caso: str, pedido: Pedido, **kwargs) -> Incidencia:
        if tipo.lower() == "reclamo":
            return IncidenciaReclamo(id_caso, pedido, kwargs.get("id_cliente"), kwargs.get("motivo"))
        raise ValueError(f"Tipo de incidencia '{tipo}' no reconocido.")


# ==========================================
# 5. EJECUCIÓN PRINCIPAL (Simulación)
# ==========================================

def ejecutar_simulacion():
    print("\n" + "="*60)
    print("--- INICIANDO SIMULADOR DE FLUJO LOGÍSTICO (DDD) ---")
    print("="*60)

    # --- CU-1: VENTAS (Creación con Builder) ---
    print("\n[CONTEXTO VENTAS] Creando y validando pedido...")
    try:
        mi_pedido = (PedidoBuilder()
            .set_identificacion("PED-999", "App Móvil")
            .set_origen("BOD-Norte", "Bodega Norte #123")
            .set_destino("Calle Falsa 123", "Homero Simpson", "555-1234")
            .set_entrega("Express", "Tarde")
            .set_logistica("Caja Mediana", 5.0) # Peso de 5kg
            .build()
        )
        print(f"-> Pedido creado correctamente. Estado: {mi_pedido.estado.value}")
        
        mi_pedido.validar()
        print(f"-> Pedido validado con éxito. Estado: {mi_pedido.estado.value}")
    except ValueError as e:
        print(f"Error de validación: {e}")
        return

    # --- CU-2 y CU-3: OPERACIONES (Singleton y Asignación) ---
    print("\n[CONTEXTO OPERACIONES] Gestionando flota y despachando...")
    
    # 1. Obtenemos el repositorio (Singleton) y agregamos un conductor
    repo_flota = RepartidorRepository()
    conductor_juan = Repartidor("REP-Juan", capacidad_maxima=20.0)
    repo_flota.registrar_repartidor(conductor_juan)
    print(f"-> Conductor {conductor_juan.id} registrado con {conductor_juan.capacidad_maxima}kg de capacidad.")

    # 2. El servicio de asignación busca disponibilidad (DIP)
    servicio_asignacion = AsignacionService(repo_flota)
    
    if servicio_asignacion.ejecutar_asignacion_automatica(mi_pedido):
        print(f"-> Asignación automática exitosa a {conductor_juan.id}. Carga actual del conductor: {conductor_juan.carga_actual}kg")
        print(f"-> Nuevo estado del pedido: {mi_pedido.estado.value}")
    else:
        print("-> No hay flota disponible para el peso requerido.")

    # 3. Flujo en terreno
    mi_pedido.iniciar_ruta()
    print(f"-> El conductor salió a reparto. Estado del pedido: {mi_pedido.estado.value}")
    
    mi_pedido.marcar_entregado()
    conductor_juan.liberar_pedido(mi_pedido)
    print(f"-> Paquete entregado. Carga actual del conductor: {conductor_juan.carga_actual}kg")
    print(f"-> Estado final en Operaciones: {mi_pedido.estado.value}")

    # --- CU-4: SOPORTE (Factory Method) ---
    print("\n[CONTEXTO SOPORTE] Procesando anomalías de postventa...")
    
    incidencia = IncidenciaFactory.crear_incidencia(
        tipo="reclamo",
        id_caso="INC-001",
        pedido=mi_pedido,
        id_cliente="CLI-Homero",
        motivo="La caja llegó golpeada en una esquina."
    )
    print(f"-> Incidencia generada. Estado: {incidencia.estado.value}")
    
    incidencia.procesar()
    print(f"-> Estado de la incidencia: {incidencia.estado.value}")

    # Acción de compensación (Función inyectada)
    def emitir_cupon(pedido_afectado):
        print(f"*** ACCIÓN AUTOMÁTICA: Emitiendo cupón de descuento por daños en {pedido_afectado.id} ***")

    incidencia.resolver(
        detalle_resolucion="Se aprueba compensación al cliente por daño estético en embalaje.",
        accion_compensatoria=emitir_cupon
    )
    print(f"-> Incidencia cerrada exitosamente. Estado: {incidencia.estado.value}")

    print("\n" + "="*60)
    print("--- FIN DE LA SIMULACIÓN ---")
    print("="*60 + "\n")

if __name__ == "__main__":
    ejecutar_simulacion()