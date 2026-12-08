# Modelo de Datos y Diagrama de Relaciones

## 1. Catálogo de identificadores únicos

| Prefijo | Entidad | Formato de ejemplo | Relación obligatoria |
|---|---|---|---|
| `PROD` | Producto | `PROD-0001` | Raíz del portafolio (`clave_normalizada` única) |
| `TASK` | Tarea operativa | `TASK-0001` | `producto_id → PROD-xxxx` |
| `SUB` | Subtarea | `SUB-0001` | `producto_id → PROD-xxxx`, `tarea_id → TASK-xxxx` |
| `DEL` | Entregable | `DEL-0001` | `producto_id → PROD-xxxx` (opcional `tarea_id`) |
| `PR` | Pull Request (registro interno) | `PR-0001` | Dedupe por `(proveedor, repositorio, id_original)`; `producto_id`, `tarea_id` |
| `DEC` | Decisión importante | `DEC-0001` | `producto_id → PROD-xxxx`, `responsable` obligatorio |
| `SCP` | Cambio de alcance | `SCP-0001` | `producto_id → PROD-xxxx`, aprobación explícita |
| `UX` | Cambio de Look & Feel / UX-UI | `UX-0001` | `producto_id → PROD-xxxx`, versión y aprobación |
| `QA` | Prueba QA y Testing | `QA-0001` | `producto_id → PROD-xxxx` (opcional `tarea_id`, `del_id`, `pr_id`) |
| `REL` | Release y despliegue | `REL-0001` | `producto_id → PROD-xxxx` (entregables, PRs y QAs asociados) |
| `AUD` | Registro de auditoría | `AUD-0001` | Inmutable (`quién`, `rol`, `cuándo`, `qué`, `entidad_id`) |

---

## 2. Diagrama entidad-relación (Mermaid)

```mermaid
erDiagram
    PRODUCTO ||--o{ TAREA : "contiene (producto_id)"
    PRODUCTO ||--o{ SUBTAREA : "agrupa (producto_id)"
    TAREA ||--o{ SUBTAREA : "descompone (tarea_id)"
    TAREA }o--o{ TAREA : "depende de (dependencias)"

    PRODUCTO ||--o{ ENTREGABLE : "exige (producto_id)"
    TAREA ||--o{ ENTREGABLE : "origina (tarea_id)"

    PRODUCTO ||--o{ PULL_REQUEST : "vincula (producto_id)"
    TAREA ||--o{ PULL_REQUEST : "implementa (tarea_id)"

    PRODUCTO ||--o{ DECISION : "registra (producto_id)"
    DECISION }o--o{ TAREA : "impacta (tareas_afectadas)"
    DECISION }o--o{ ENTREGABLE : "impacta (entregables_afectados)"

    PRODUCTO ||--o{ CAMBIO_ALCANCE : "controla (producto_id)"
    CAMBIO_ALCANCE }o--o{ TAREA : "agrega (nuevas_tareas)"
    CAMBIO_ALCANCE }o--o{ ENTREGABLE : "afecta (entregables_afectados)"

    PRODUCTO ||--o{ CAMBIO_UX : "evoluciona (producto_id)"
    TAREA ||--o{ CAMBIO_UX : "ejecuta (tarea_id)"

    PRODUCTO ||--o{ PRUEBA_QA : "verifica (producto_id)"
    TAREA ||--o{ PRUEBA_QA : "prueba (tarea_id)"
    ENTREGABLE ||--o{ PRUEBA_QA : "valida (entregable_id)"
    PULL_REQUEST ||--o{ PRUEBA_QA : "evalúa (pr_id)"

    PRODUCTO ||--o{ RELEASE : "despliega (producto_id)"
    RELEASE }o--o{ ENTREGABLE : "incluye (entregables_incluidos)"
    RELEASE }o--o{ PULL_REQUEST : "incluye (prs_incluidos)"
    RELEASE }o--o{ PRUEBA_QA : "verifica (qa_validaciones)"

    PRODUCTO ||--o{ AUDITORIA : "traza (producto_id)"

    PRODUCTO {
        string id PK "PROD-0001"
        string clave_normalizada UK
        string nombre
        string descripcion
        string estado
        int porcentaje_avance "Preservado de status.md"
        string responsable_principal
        list equipo
        string fecha_inicio
        string fecha_fin
        string alcance_original
        string alcance_actual
        int alcance_actual_version
        list versiones_alcance
        dict diseno_original
        list repositorios
    }

    TAREA {
        string id PK "TASK-0001"
        string producto_id FK
        string nombre
        string descripcion
        string tipo
        string responsable
        string prioridad
        string estado "Workflow configurable"
        string fecha_creacion
        string fecha_inicio
        string fecha_limite
        int porcentaje_avance "Calculado automáticamente"
        list dependencias
        list criterios_aceptacion
        list evidencias
        list comentarios
        list historial_cambios
    }

    SUBTAREA {
        string id PK "SUB-0001"
        string producto_id FK
        string tarea_id FK
        string texto
        bool hecha
        string responsable
        string fecha_limite
    }

    ENTREGABLE {
        string id PK "DEL-0001"
        string producto_id FK
        string tarea_id FK
        string nombre
        string descripcion
        string responsable
        string fecha_comprometida
        string evidencia_url
        string version
        bool obligatorio
        string estado_validacion
        string aprobador
        string fecha_aprobacion
    }

    PULL_REQUEST {
        string id PK "PR-0001"
        string producto_id FK
        string tarea_id FK
        string proveedor "github | gitlab"
        string id_original "Clave dedupe"
        string url
        string repositorio
        string rama_origen
        string rama_destino
        string autor
        list revisores
        string estado
        string fecha_apertura
        string fecha_aprobacion
        string fecha_merge
        list archivos_afectados
        list componentes_afectados
    }

    DECISION {
        string id PK "DEC-0001"
        string producto_id FK
        string titulo
        string contexto
        string problema
        list alternativas
        string decision_final
        string justificacion
        string responsable
        string aprobador
        string estado
        string fecha
        string impacto
        list historial_inalterable
    }

    CAMBIO_ALCANCE {
        string id PK "SCP-0001"
        string producto_id FK
        string titulo
        string alcance_original
        string cambio_solicitado
        string solicitante
        string justificacion
        string impacto_cronograma
        string impacto_presupuesto
        string impacto_tecnico
        string impacto_funcional
        string aprobador
        string estado
        int version_alcance_resultante
    }

    CAMBIO_UX {
        string id PK "UX-0001"
        string producto_id FK
        string tarea_id FK
        string titulo
        string version
        string responsable
        string justificacion
        string tipo_cambio
        string evidencia_antes
        string evidencia_despues
        string estado
        string aprobador
    }

    PRUEBA_QA {
        string id PK "QA-0001"
        string producto_id FK
        string tarea_id FK
        string entregable_id FK
        string pr_id FK
        string nombre
        string tipo
        string responsable
        string estado
        string fecha
        string evidencia
    }

    RELEASE {
        string id PK "REL-0001"
        string producto_id FK
        string version
        string ambiente
        string estado
        string fecha
        string responsable
        string aprobador
    }

    AUDITORIA {
        string id PK "AUD-0001"
        string fecha
        string quien
        string rol
        string accion
        string entidad_tipo
        string entidad_id
        string producto_id FK
        string detalle
    }
```

---

## 3. Reglas de integridad y trazabilidad implementadas

1. **Unicidad de productos:** `clave_normalizada` garantiza que un producto compartido por varios desarrolladores en `status.md` se represente como un único `PROD-xxxx`, conservando todas sus asignaciones en `asignaciones_status`.
2. **Trazabilidad jerárquica:**
   - Toda `TASK-xxxx` requiere un `producto_id` existente.
   - Toda `SUB-xxxx` creada en PM requiere `tarea_id` y `producto_id` coherentes (las subtareas heredadas del bloque `#### Subtareas` de `status.md` se muestran claramente etiquetadas sin inventar tareas padre).
3. **Cálculo verificable de avance de tareas:** El `porcentaje_avance` de una `TASK-xxxx` se calcula automáticamente a partir de sus subtareas y criterios de aceptación verificados; cuando hay criterios/subtareas pendientes, no permite cerrarla como `Completada` sin verificarlos o completarlos.
4. **Transiciones de estado controladas:** Las tareas solo pueden moverse por transiciones válidas definidas en `config_workflow.transiciones_tarea` (personalizable por Admin).
5. **Compuerta de entregables obligatorios:** Ningún producto puede marcarse como entregado (`Producción`) ni un `REL-xxxx` puede pasar a `Desplegado` en ambiente `Producción` si existen entregables obligatorios sin evidencia o sin aprobación (`estado_validacion == "Aprobado"`).
6. **Control estricto de cambios de alcance:** `producto.alcance_actual` y `producto.versiones_alcance` solo se actualizan cuando un `SCP-xxxx` recibe estado explícito `"Aprobado"` por un Administrador.
7. **Historial inalterable en decisiones:** Cada `DEC-xxxx` mantiene una lista `historial_inalterable` de solo anexado (`append-only`), además del registro global `AUD-xxxx`.
8. **Deduplicación de Pull Requests:** Al sincronizar o registrar PRs/MRs de GitHub o GitLab, la clave `(proveedor, repositorio_normalizado, id_original)` (y respaldo por URL) actualiza el registro `PR-xxxx` existente sin duplicarlo.
9. **Evidencia visual en Look & Feel:** Para aprobar un cambio visual `UX-xxxx` (excepto registro base), se exige versión, responsable, justificación y evidencia antes/después.
