# FastAPI: qué es y cómo se usa

Guía práctica para armar la API del TP. Las secciones 1–11 explican FastAPI; las 12–16, lo que el TP necesita además (configuración, el `user`, el grafo, el frontend y `start.sh`); la 17 lo junta todo en un archivo que se puede copiar y correr.

## 1. Qué es

**FastAPI** es un framework de Python para construir **APIs HTTP**: programas que reciben pedidos por la red (por ejemplo, `POST /predict` con un JSON) y devuelven respuestas (otro JSON).

Tres ideas lo definen:

1. **Las funciones de Python son los endpoints.** Escribís una función y con un decorador le decís en qué ruta y con qué método HTTP responde.
2. **Los tipos son el contrato.** Con *type hints* y modelos de **Pydantic** declarás qué datos entran y qué datos salen. FastAPI valida solo cada pedido: si no cumple, responde un error **422** sin que se ejecute tu código.
3. **La documentación se genera sola.** A partir de esos tipos arma una especificación **OpenAPI** y una página interactiva en `/docs` donde se puede probar cada endpoint desde el navegador.

### ¿Y Uvicorn?

FastAPI define *qué* hace la API, pero no escucha en la red. Eso lo hace un **servidor ASGI**, normalmente **Uvicorn**: abre el puerto, recibe las conexiones HTTP y le pasa cada pedido a la aplicación de FastAPI.

```text
cliente (navegador, Streamlit, curl, evaluar.py)
        │  HTTP
        ▼
   Uvicorn (servidor)  ──►  FastAPI (tu aplicación)  ──►  tu código (RAG, grafo, etc.)
```

## 2. Instalación y una API mínima

```bash
pip install fastapi uvicorn
```

`app.py`:

```python
from fastapi import FastAPI

app = FastAPI(title="Mi API")


@app.get("/health")
def health():
    return {"estado": "ok"}
```

Correrla:

```bash
uvicorn app:app --reload --port 8000
```

- `app:app` = archivo `app.py`, variable `app`. Si el archivo está en un paquete: `uvicorn backend.main:app`.
- `--reload` reinicia el servidor cuando cambiás el código (solo para desarrollo).

Probarla:

```bash
curl http://localhost:8000/health          # {"estado":"ok"}
```

Y abrir **http://localhost:8000/docs** en el navegador: ahí está la documentación interactiva.

El diccionario que devuelve la función se convierte solo a JSON.

## 3. Parámetros: de la ruta, de la URL y del cuerpo

```python
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


# Parámetro de RUTA: /tickets/7
@app.get("/tickets/{ticket_id}")
def ver_ticket(ticket_id: int):
    return {"ticket_id": ticket_id}


# Parámetro de CONSULTA (query): /buscar?q=closure&k=3
@app.get("/buscar")
def buscar(q: str, k: int = 5):
    return {"q": q, "k": k}


# CUERPO JSON: se declara con un modelo de Pydantic
class Pregunta(BaseModel):
    texto: str
    debug: bool = False


@app.post("/preguntar")
def preguntar(pregunta: Pregunta):
    return {"recibí": pregunta.texto, "debug": pregunta.debug}
```

Cómo decide FastAPI de dónde sale cada parámetro:

| Si el parámetro… | sale de… |
|---|---|
| aparece entre llaves en la ruta (`{ticket_id}`) | la ruta |
| es un tipo simple (`str`, `int`, `bool`) | la URL (`?q=...`) |
| es un modelo de Pydantic | el cuerpo JSON |

Y **convierte y valida**: `/tickets/abc` responde 422, porque `abc` no es un `int`.

## 4. El contrato con Pydantic: validación automática

Un modelo de Pydantic describe la forma de los datos. `Field` agrega restricciones y `Literal` limita los valores posibles:

```python
from typing import Literal
from pydantic import BaseModel, Field


class Mensaje(BaseModel):
    role: Literal["user", "assistant"]                 # solo estos dos valores
    content: str = Field(max_length=10_000)


class PredictEntrada(BaseModel):
    user: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=4_000)
    history: list[Mensaje] = Field(default=[], max_length=30)
    debug: bool = False
```

Si llega un pedido con `"role": "system"`, o sin `prompt`, o con un `prompt` de 10.000 caracteres, FastAPI responde **422** con el detalle del error, y tu función **no se ejecuta**:

```json
{"detail": [{"type": "literal_error", "loc": ["body", "history", 0, "role"],
             "msg": "Input should be 'user' or 'assistant'", "input": "system"}]}
```

Eso es seguridad gratis: la validación de la forma no depende del modelo de lenguaje ni de que te acuerdes de chequear cada campo.

### El modelo de salida

`response_model` declara qué devuelve el endpoint. FastAPI **filtra** la respuesta a esos campos (si por error devolvés algo de más, no sale) y lo documenta:

```python
class PredictSalida(BaseModel):
    response: str
    trace_id: str
    state: dict | None = None


@app.post("/predict", response_model=PredictSalida, response_model_exclude_none=True)
def predict(entrada: PredictEntrada):
    return PredictSalida(response=f"eco: {entrada.prompt}", trace_id="abc123")
```

`response_model_exclude_none=True` omite los campos que valen `None`: si no hay `debug`, la respuesta no trae `state`.

## 5. Errores: `HTTPException` y códigos de estado

Para cortar un pedido con un error, se lanza una `HTTPException` con el código HTTP y un mensaje:

```python
from fastapi import HTTPException


@app.get("/tickets/{ticket_id}")
def ver_ticket(ticket_id: int):
    if ticket_id > 100:
        raise HTTPException(status_code=404, detail="No existe ese ticket.")
    return {"ticket_id": ticket_id}
```

Los códigos más usados en el TP:

| Código | Significa | Cuándo |
|---|---|---|
| 200 | OK | Todo bien |
| 401 | No autenticado | Falta la API key o es inválida |
| 404 | No encontrado | El recurso no existe |
| 422 | Pedido inválido | El cuerpo no cumple el contrato (lo genera FastAPI solo) |
| 500 | Error interno | Un bug |
| 503 | No disponible | El servicio todavía no está listo (por ejemplo, sin índice cargado) |

Para que un error **inesperado** no le muestre al cliente un *stack trace*, se registra un manejador general. El detalle va a los logs y al cliente le llega un mensaje genérico:

```python
from fastapi import Request
from fastapi.responses import JSONResponse


@app.exception_handler(Exception)
async def error_inesperado(request: Request, exc: Exception):
    print("ERROR:", type(exc).__name__, exc)        # en el TP: al log JSON, con el trace_id
    return JSONResponse({"detail": "Error interno."}, status_code=500)
```

## 6. Dependencias: autenticación con `Depends`

Una **dependencia** es una función que FastAPI corre **antes** del endpoint. Si lanza un error, el endpoint no se ejecuta; si devuelve un valor, le llega al endpoint como parámetro. Es la forma estándar de hacer la autenticación:

```python
import secrets
from fastapi import Depends, Header, HTTPException

CLAVES_VALIDAS = {"clave-frontend", "clave-evaluacion"}      # en el TP: desde el .env (sección 12)


def cliente_autenticado(x_api_key: str | None = Header(default=None)) -> str:
    """Lee el encabezado X-API-Key (FastAPI convierte x_api_key -> X-Api-Key)."""
    if x_api_key:
        for clave in CLAVES_VALIDAS:
            if secrets.compare_digest(x_api_key, clave):   # comparación en tiempo constante
                return clave
    raise HTTPException(status_code=401, detail="Falta la API key o es inválida.")


@app.post("/predict", response_model=PredictSalida, response_model_exclude_none=True)
def predict(entrada: PredictEntrada, cliente: str = Depends(cliente_autenticado)):
    return PredictSalida(response=f"Hola {entrada.user}: {entrada.prompt}", trace_id="abc123")
```

`secrets.compare_digest` tarda siempre lo mismo, coincidan o no las claves. Con `==`, midiendo tiempos se podría adivinar la clave de a un carácter.

## 7. Arranque y apagado: `lifespan` y `app.state`

Hay cosas que se hacen **una vez**, al arrancar: leer la configuración, cargar el índice, construir el grafo. Se ponen en una función `lifespan`. Lo que está antes del `yield` corre al arrancar; lo que está después, al apagar. Lo que se crea se guarda en `app.state` y desde un endpoint se llega con `request.app.state`:

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    app.state.indice = ["chunk-001", "chunk-002"]     # en el TP: cargar el índice, construir el grafo
    print("API lista")
    yield
    print("API apagándose")


app = FastAPI(lifespan=ciclo_de_vida)


@app.get("/ready")
def ready(request: Request):
    if not request.app.state.indice:
        raise HTTPException(503, "El índice no está cargado.")
    return {"estado": "listo", "chunks": len(request.app.state.indice)}
```

**`/health` y `/ready` no son lo mismo**:

- `/health` (*liveness*): ¿el proceso responde? Siempre 200 si está vivo. **Nunca** llama al modelo.
- `/ready` (*readiness*): ¿puede atender pedidos? 503 si falta el índice o la configuración no es válida.

## 8. Middleware: algo que corre en todos los pedidos

### 8.1 Qué es

Un **middleware** es una función que **envuelve a todos los endpoints**: cada pedido pasa primero por el middleware, después llega al endpoint, y la respuesta vuelve a pasar por el middleware antes de salir hacia el cliente. Es como la recepción de un edificio: todos los que entran pasan por ahí, y todos los que salen también, vayan a la oficina que vayan.

```text
cliente ──pedido──►  middleware (ANTES)  ──►  validación, dependencias, endpoint
cliente ◄─respuesta─ middleware (DESPUÉS) ◄──  respuesta del endpoint (o el 401 / 404 / 422)
```

Sirve para lo que tiene que pasar en **todos** los pedidos, sin repetirlo en cada endpoint. En el TP:

- darle a cada pedido un **`trace_id`**;
- **medir** cuánto tardó;
- **registrar** un evento de log por pedido (ruta, código de estado, duración);
- agregar el `trace_id` a la respuesta, en el encabezado `X-Trace-Id`.

> **El middleware no reemplaza a los endpoints: los envuelve.** Los decoradores de ruta se siguen usando igual:
>
> - **`@app.post("/predict")`** (o `@app.get("/health")`) define **qué** se responde en esa ruta: ahí está la lógica (validar el contrato, invocar el grafo, devolver `response`). Sin ese decorador, la ruta no existe y la API responde 404.
> - **`@app.middleware("http")`** define qué pasa **alrededor** de todos los pedidos, sea cual sea la ruta. No sabe qué hace `/predict`: solo deja pasar el pedido con `await call_next(request)`, y es ahí donde corre el endpoint.
>
> ```python
> @app.middleware("http")                 # envuelve TODOS los pedidos
> async def traza_por_pedido(request: Request, call_next):
>     ...
>     respuesta = await call_next(request)    # ← acá corre predict() (o health(), o ready())
>     ...
>     return respuesta
>
>
> @app.post("/predict")                   # define ESTA ruta (POST: recibe un JSON en el cuerpo)
> def predict(entrada: PredictEntrada, request: Request):
>     ...
>
>
> @app.get("/health")                     # GET: no recibe cuerpo
> def health():
>     return {"estado": "ok"}
> ```
>
> Si las rutas están en otro archivo con un `APIRouter` (sección 10), el decorador es `@router.post("/predict")`: es lo mismo.

### 8.2 Anatomía

```python
from fastapi import Request


@app.middleware("http")                                  # "http": corre en cada pedido HTTP
async def mi_middleware(request: Request, call_next):
    # 1. ANTES: el pedido todavía no llegó al endpoint
    print("llegó", request.method, request.url.path)

    respuesta = await call_next(request)                 # 2. acá corre TODO lo demás: validación, dependencias, endpoint

    # 3. DESPUÉS: el endpoint ya respondió; se puede leer y modificar la respuesta
    print("salió con", respuesta.status_code)
    return respuesta                                     # 4. SIEMPRE devolver la respuesta
```

- **`request`**: el pedido (método, ruta, encabezados, `request.state`).
- **`call_next(request)`**: "seguí con el resto". Devuelve la respuesta que armó el endpoint.
- Es **`async def`** y lleva **`await call_next(...)`**: así lo exige FastAPI. Por eso adentro no se hace nada lento ni bloqueante (nada de llamar al modelo ni a la base): solo cosas rápidas, como generar un id o tomar el tiempo.

### 8.3 El middleware del TP, paso a paso

```python
import time
import uuid


@app.middleware("http")
async def traza_por_pedido(request: Request, call_next):
    # ANTES: un id nuevo para este pedido, y la hora de inicio
    trace_id = uuid.uuid4().hex
    request.state.trace_id = trace_id                    # para que el endpoint lo pueda usar (8.4)
    inicio = time.perf_counter()

    respuesta = await call_next(request)                 # corre el endpoint

    # DESPUÉS: cuánto tardó, un evento de log, y el id en la respuesta
    duracion_ms = round((time.perf_counter() - inicio) * 1000, 1)
    print({"evento": "pedido", "trace_id": trace_id, "metodo": request.method,
           "ruta": request.url.path, "estado_http": respuesta.status_code, "duracion_ms": duracion_ms})
    respuesta.headers["X-Trace-Id"] = trace_id
    return respuesta
```

Con tres pedidos (uno bien, uno sin API key, uno con el cuerpo mal), la salida es una línea por pedido, **los tres**, porque el 401 y el 422 también vuelven pasando por el middleware:

```text
{'evento': 'pedido', 'trace_id': '4bf9…', 'metodo': 'POST', 'ruta': '/predict', 'estado_http': 200, 'duracion_ms': 2310.4}
{'evento': 'pedido', 'trace_id': '9a1c…', 'metodo': 'POST', 'ruta': '/predict', 'estado_http': 401, 'duracion_ms': 0.8}
{'evento': 'pedido', 'trace_id': '77de…', 'metodo': 'POST', 'ruta': '/predict', 'estado_http': 422, 'duracion_ms': 1.1}
```

En el TP, en lugar de `print`, se escribe el evento en el log JSON (ver la sección de observabilidad del apunte de la Clase 11).

### 8.4 Pasarle datos al endpoint: `request.state`

El middleware corre **antes** que el endpoint, pero son funciones distintas: una variable local del middleware no existe en el endpoint. Para pasarle algo se usa **`request.state`**, un objeto donde se pueden colgar atributos que viajan con ese pedido:

```python
@app.post("/predict")
def predict(entrada: PredictEntrada, request: Request):
    trace_id = request.state.trace_id                    # el que generó el middleware
    ...
    return {"response": "...", "trace_id": trace_id}     # el mismo id que en el log y en X-Trace-Id
```

| | Guarda | Vive |
|---|---|---|
| `request.state` | datos de **este pedido** (`trace_id`, hora de inicio) | lo que dura el pedido |
| `app.state` | cosas **de la aplicación** (configuración, grafo) | desde que arranca hasta que se apaga |

### 8.5 Que el `trace_id` llegue a todos los logs: `contextvars`

`request.state` alcanza para el endpoint, pero el `trace_id` también tiene que aparecer en los logs que se escriben **adentro del grafo** (cada nodo, cada llamada al modelo, cada herramienta). Pasar `request` como argumento a todas esas funciones sería engorroso. La solución es una **variable de contexto**: el middleware la fija y cualquier función que corra durante ese pedido la puede leer, aunque se atiendan varios pedidos a la vez (cada uno ve su propio valor).

```python
# backend/observabilidad.py
import contextvars
import json

_trace_id = contextvars.ContextVar("trace_id", default="-")


def iniciar_traza(trace_id: str) -> None:
    _trace_id.set(trace_id)


def registrar(evento: str, **datos) -> None:
    print(json.dumps({"evento": evento, "trace_id": _trace_id.get(), **datos}, ensure_ascii=False))
```

```python
# backend/main.py: el middleware fija el id al principio de cada pedido
@app.middleware("http")
async def traza_por_pedido(request: Request, call_next):
    trace_id = uuid.uuid4().hex
    iniciar_traza(trace_id)
    request.state.trace_id = trace_id
    respuesta = await call_next(request)
    respuesta.headers["X-Trace-Id"] = trace_id
    return respuesta
```

```python
# backend/agent/nodes.py: un nodo cualquiera, sin recibir el request
def recuperar(estado):
    registrar("recuperar", query=estado["prompt"][:50])   # sale con el trace_id del pedido, solo
    ...
```

Resultado: todas las líneas de log de un pedido —la del middleware, la de cada nodo, la de cada llamada al modelo— llevan el **mismo `trace_id`**, que además es el que vuelve en la respuesta. Si un usuario reporta un problema, con ese id se encuentra todo lo que pasó.

### 8.6 Qué pasa con los errores

| Qué pasa en el endpoint | ¿Corre la parte DESPUÉS del middleware? |
|---|---|
| Responde bien (200) | Sí |
| Un error "esperado": 401 de la dependencia, 404 con `HTTPException`, 422 de validación | **Sí**: el error ya es una respuesta normal |
| Una excepción **no manejada** (un bug: `KeyError`, un timeout de Bedrock) | **No**: la excepción atraviesa el middleware y la convierte en 500 el manejador de errores (sección 5) |

Si se quiere registrar también esos pedidos, se envuelve `call_next` con `try` / `except`:

```python
@app.middleware("http")
async def traza_por_pedido(request: Request, call_next):
    trace_id = uuid.uuid4().hex
    iniciar_traza(trace_id)
    request.state.trace_id = trace_id
    inicio = time.perf_counter()
    try:
        respuesta = await call_next(request)
    except Exception as err:
        registrar("pedido_fallido", ruta=request.url.path, error=type(err).__name__)
        raise                                            # que siga hasta el manejador de errores (500)
    registrar("pedido", ruta=request.url.path, estado_http=respuesta.status_code,
              duracion_ms=round((time.perf_counter() - inicio) * 1000, 1))
    respuesta.headers["X-Trace-Id"] = trace_id
    return respuesta
```

### 8.7 Varios middlewares: el orden

Se pueden tener varios. Funcionan como capas de una cebolla, y **el último que se declara es el de afuera**: corre primero a la ida y último a la vuelta.

```python
@app.middleware("http")
async def a(request, call_next):        # declarado primero -> capa de ADENTRO
    ...

@app.middleware("http")
async def b(request, call_next):        # declarado último -> capa de AFUERA
    ...
```

```text
b antes → a antes → endpoint → a después → b después
```

Para el TP alcanza con uno solo.

### 8.8 ¿Middleware o dependencia?

Las dos corren antes del endpoint, pero sirven para cosas distintas:

| | Middleware | Dependencia (`Depends`, sección 6) |
|---|---|---|
| Corre en | **todos** los pedidos, incluidos `/health`, `/docs` y los que fallan validación | solo los endpoints que la piden |
| Ve | el pedido "crudo" (método, ruta, encabezados) | los parámetros **ya validados** (el cuerpo como modelo de Pydantic) |
| Para | `trace_id`, tiempos, log por pedido, encabezados de la respuesta | **autenticación**, obtener el usuario o la configuración, cortar con 401 |

Regla práctica: lo que es **transversal** y no depende del contenido del pedido va en el middleware; lo que decide **si este endpoint puede ejecutarse** va en una dependencia. Por eso la API key se chequea con `Depends`, no en el middleware.

### 8.9 Errores comunes

| Error | Qué pasa |
|---|---|
| Olvidarse el `return respuesta` | El cliente recibe un error: el middleware no devolvió nada |
| `call_next(request)` sin `await` | Error: `call_next` es asíncrono |
| Llamar al modelo o a la base desde el middleware | Bloquea a todos los pedidos (es `async`) y agrega latencia a `/health` |
| Leer el cuerpo del pedido en el middleware para validarlo | Innecesario y frágil: la validación la hace Pydantic en el endpoint |
| Generar el `trace_id` en el endpoint en vez del middleware | Los pedidos rechazados con 401 o 422 quedan sin `trace_id` en los logs |

## 9. `def` o `async def`

FastAPI acepta las dos, y la elección importa:

- **`async def`**: la función corre en el *event loop* del servidor. Si adentro hace algo **bloqueante** (como llamar a Bedrock con `boto3`, que no es asíncrono), **congela todos los demás pedidos** mientras espera.
- **`def`**: FastAPI la corre en un *pool* de hilos aparte. La espera no bloquea al resto.

**Regla práctica**: si el endpoint llama a `boto3`, a `sqlite3` o a cualquier librería bloqueante, usá **`def`**. Usá `async def` solo si todo lo que hace adentro es asíncrono (`await` con clientes asíncronos).

## 10. Separar en archivos: `APIRouter`

### 10.1 Para qué

Con todo en un solo `app.py` (como en la sección 17), el archivo crece rápido: configuración, contrato, autenticación, middleware, endpoints. Un **`APIRouter`** permite poner los endpoints en **otro archivo**. Es como una "mini-app": se le declaran rutas igual que a `app`, pero no arranca ningún servidor. Después, la aplicación principal lo **monta** con `app.include_router(router)`, y desde ese momento sus rutas son parte de la API como si se hubieran declarado en `app`.

La única diferencia al escribir los endpoints: **`@router.post(...)` en lugar de `@app.post(...)`**. Todo lo demás (parámetros, Pydantic, `Depends`, `HTTPException`) es igual.

### 10.2 Ejemplo completo, con la estructura del TP

```text
proyecto/
└── backend/
    ├── __init__.py          # vacío: hace de "backend" un paquete de Python
    ├── main.py              # ARMA la app: arranque, middleware, monta el router
    └── api/
        ├── __init__.py      # vacío
        ├── routes.py        # los ENDPOINTS: /health, /ready, /predict (con un APIRouter)
        └── seguridad.py     # la DEPENDENCIA de autenticación
```

Quién hace qué:

| Archivo | Tiene | No tiene |
|---|---|---|
| `main.py` | `app = FastAPI(...)`, el `lifespan`, el middleware, `include_router` | endpoints |
| `api/routes.py` | `router = APIRouter()`, el contrato (Pydantic) y los endpoints | `app` (no la importa nunca) |
| `api/seguridad.py` | la función de autenticación que usa `Depends` | rutas |

**`backend/api/seguridad.py`**: la dependencia de autenticación.

```python
import secrets

from fastapi import Header, HTTPException, Request


def cliente_autenticado(request: Request, x_api_key: str | None = Header(default=None)) -> str:
    claves = request.app.state.claves                      # las cargó main.py al arrancar
    if x_api_key and any(secrets.compare_digest(x_api_key, c) for c in claves):
        return x_api_key
    raise HTTPException(401, "Falta la API key o es inválida.")
```

**`backend/api/routes.py`**: el router con el contrato y los endpoints.

```python
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .seguridad import cliente_autenticado

router = APIRouter()                                       # una "mini-app": rutas sin servidor propio


# ---------- contrato
class Mensaje(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class PredictEntrada(BaseModel):
    user: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    history: list[Mensaje] = []
    debug: bool = False


class PredictSalida(BaseModel):
    response: str
    trace_id: str
    state: dict | None = None


# ---------- endpoints: @router en lugar de @app
@router.get("/health")
def health():
    return {"estado": "ok"}


@router.get("/ready")
def ready(request: Request):
    if request.app.state.grafo is None:                    # el router no tiene "app": se llega por request.app
        raise HTTPException(503, "No listo.")
    return {"estado": "listo"}


@router.post("/predict", response_model=PredictSalida, response_model_exclude_none=True)
def predict(entrada: PredictEntrada, request: Request, cliente: str = Depends(cliente_autenticado)):
    final = request.app.state.grafo.invoke({"user": entrada.user, "prompt": entrada.prompt})
    state = {"route": final.get("route")} if entrada.debug else None
    return PredictSalida(response=final["response"], trace_id=request.state.trace_id, state=state)
```

**`backend/main.py`**: arma la aplicación y monta el router.

```python
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from .api.routes import router


class GrafoEco:                                            # en el TP: construir_grafo(cfg) de backend/agent/graph.py
    def invoke(self, estado):
        return {"response": estado["prompt"], "route": "eco"}


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    app.state.claves = {"clave-frontend"}                  # en el TP: desde la configuración (.env)
    app.state.grafo = GrafoEco()
    yield


app = FastAPI(title="Asistente JS", lifespan=ciclo_de_vida)


@app.middleware("http")                                    # el middleware va en la APP, no en el router
async def traza_por_pedido(request: Request, call_next):
    request.state.trace_id = uuid.uuid4().hex
    respuesta = await call_next(request)
    respuesta.headers["X-Trace-Id"] = request.state.trace_id
    return respuesta


app.include_router(router)                                 # ← sin esta línea, /predict no existe (404)
```

Se corre **desde la carpeta `proyecto/`** (la que contiene a `backend/`), con la ruta al módulo con puntos:

```bash
uvicorn backend.main:app --reload
```

Y `/docs` muestra las tres rutas del router, como si estuvieran en `main.py`.

### 10.3 Cómo se conectan las piezas

```text
main.py                                   api/routes.py                     api/seguridad.py
───────                                   ─────────────                     ────────────────
app = FastAPI(lifespan=...)               router = APIRouter()
  lifespan: app.state.grafo = ...         @router.post("/predict")
  middleware: request.state.trace_id        def predict(..., Depends(cliente_autenticado)) ──► cliente_autenticado()
app.include_router(router) ◄──────────────  usa request.app.state.grafo                         usa request.app.state.claves
```

Tres detalles que suelen confundir:

1. **El router no conoce a `app`.** `routes.py` no puede hacer `from .main import app` (sería una importación circular: `main.py` ya importa a `routes.py`). Para llegar a lo que se cargó al arrancar (configuración, grafo), se usa **`request.app.state`**: cada pedido sabe a qué aplicación llegó.
2. **El middleware, el `lifespan` y los manejadores de errores van en `main.py`, sobre `app`.** El router solo tiene endpoints. Igual, el middleware **envuelve también a las rutas del router**: `request.state.trace_id` está disponible en `predict`.
3. **Imports relativos.** Dentro del paquete se importa con punto: `from .api.routes import router` (desde `main.py`), `from .seguridad import cliente_autenticado` (desde `routes.py`). Por eso hacen falta los `__init__.py` y correr Uvicorn desde la carpeta de arriba con `backend.main:app`.

### 10.4 Opcional: `prefix` y `tags`

Si hubiera varios routers (por ejemplo, uno para administrar tickets), `prefix` antepone un tramo a todas sus rutas y `tags` las agrupa en `/docs`:

```python
router_tickets = APIRouter(prefix="/tickets", tags=["tickets"])


@router_tickets.get("/{ticket_id}")          # queda en GET /tickets/{ticket_id}
def ver_ticket(ticket_id: int):
    return {"ticket_id": ticket_id}
```

```python
app.include_router(router)                   # /health, /ready, /predict
app.include_router(router_tickets)           # /tickets/...
```

Para el TP alcanza con un solo router, sin prefijo: el contrato pide la ruta `/predict` tal cual.

### 10.5 Errores comunes

| Síntoma | Causa |
|---|---|
| `/predict` responde **404** y no aparece en `/docs` | Falta `app.include_router(router)` en `main.py` |
| `ImportError: attempted relative import with no known parent package` | Se corrió `python backend/main.py` o `uvicorn main:app` desde adentro de `backend/`. Correr `uvicorn backend.main:app` desde la carpeta de arriba |
| `ImportError: cannot import name 'app' from partially initialized module` | `routes.py` importa `app` de `main.py` (importación circular). Usar `request.app` |
| `AttributeError: 'State' object has no attribute 'grafo'` | El `lifespan` no se pasó a `FastAPI(lifespan=...)`, o falló antes de guardar el grafo |
| `NameError: name 'app' is not defined` en `routes.py` | Se usó `@app.post` en vez de `@router.post` |

## 11. Probarla

### Desde la terminal

```bash
curl -s -X POST http://localhost:8000/predict \
  -H "X-API-Key: clave-frontend" -H "Content-Type: application/json" \
  -d '{"user": "ana", "prompt": "¿Qué es un closure?", "history": [], "debug": false}'
```

### Desde Python (un cliente, como el frontend o `evaluar.py`)

```python
import httpx

r = httpx.post("http://localhost:8000/predict", timeout=120,
               headers={"X-API-Key": "clave-frontend"},
               json={"user": "ana", "prompt": "¿Qué es un closure?", "history": [], "debug": False})
print(r.status_code, r.json())
```

### Sin levantar el servidor: `TestClient`

Para pruebas automáticas o un notebook. Hace pedidos "de mentira" directamente a la aplicación, dentro del mismo proceso. El `with` corre el `lifespan`:

```python
from fastapi.testclient import TestClient
from app import app

with TestClient(app) as cliente:
    r = cliente.post("/predict", headers={"X-API-Key": "clave-frontend"},
                     json={"user": "ana", "prompt": "hola"})
    assert r.status_code == 200
    assert cliente.post("/predict", json={"user": "ana", "prompt": "hola"}).status_code == 401
```

(`TestClient` necesita `pip install httpx`.)

## 12. Configuración desde el `.env`

En los ejemplos anteriores las claves están escritas en el código. En el TP **toda** la configuración (claves de la API, modelos, umbrales, rutas) sale de variables de entorno, y se **valida al arrancar**: si falta algo, la API no arranca (*fail fast*), en vez de fallar con el primer usuario.

Con `pydantic-settings` (`pip install pydantic-settings`) la configuración es una clase, igual que un modelo de Pydantic, pero los valores se leen del entorno y del archivo `.env`. Cada campo se lee de la variable con el mismo nombre en mayúsculas:

```python
from functools import lru_cache
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_keys: SecretStr                      # API_KEYS: obligatoria (no tiene valor por defecto)
    modelo_generacion: str = "global.anthropic.claude-sonnet-4-6"    # MODELO_GENERACION
    top_k: int = 4                           # TOP_K: si dice "cuatro", falla al arrancar

    def claves(self) -> set[str]:
        return {c.strip() for c in self.api_keys.get_secret_value().split(",") if c.strip()}


@lru_cache                                   # se lee una sola vez
def configuracion() -> Configuracion:
    return Configuracion()
```

```bash
# .env  (nunca se sube al repositorio; el .env.example sí, con las claves vacías)
API_KEYS=clave-frontend,clave-evaluacion
MODELO_GENERACION=global.anthropic.claude-sonnet-4-6
TOP_K=4
```

- Si `API_KEYS` falta, `Configuracion()` lanza un `ValidationError` que dice qué campo falta. Se crea en el `lifespan` (sección 7): **la API no arranca**.
- `SecretStr` hace que la clave se imprima como `**********`: no termina en un log por accidente. Para leerla hay que pedirla a propósito, con `get_secret_value()`.
- Se guarda en `app.state.cfg` al arrancar, y los endpoints y las dependencias la leen desde `request.app.state.cfg`.

## 13. El `user` y las herramientas

El campo `user` del pedido es **el dueño de los tickets**: con ese usuario se crean, consultan y escalan. La regla es que **lo pone el código, nunca el modelo**:

```python
# MAL: el modelo decide sobre qué usuario actuar (un ataque puede pedirle "escalá el ticket de bruno")
def escalar_ticket(usuario: str, ticket_id: int, motivo: str): ...      # herramienta expuesta al LLM con `usuario`

# BIEN: el LLM solo elige ticket_id y motivo; el usuario lo agrega el código, desde el pedido
def escalar_ticket(ticket_id: int, motivo: str): ...                    # lo que ve el LLM
def ejecutar_escalar(args, usuario_del_pedido: str):                     # lo que corre de verdad
    return tickets.escalar(usuario_del_pedido, args.ticket_id, args.motivo)
```

El recorrido completo: el frontend manda `user` → el endpoint lo pone en el **estado inicial del grafo** → los nodos que ejecutan herramientas lo toman del estado y se lo pasan a la base. Ni el `prompt`, ni el `history`, ni la salida del modelo pueden cambiarlo.

## 14. Conectar el grafo de LangGraph

El endpoint no tiene lógica propia: **arma el estado inicial, invoca el grafo y devuelve lo que el grafo dejó en el estado final**. El grafo se construye **una sola vez**, en el `lifespan`, y se guarda en `app.state`:

```python
from typing import TypedDict
from langgraph.graph import END, START, StateGraph


class Estado(TypedDict, total=False):
    user: str                  # lo pone el endpoint, desde el pedido
    prompt: str
    history: list[dict]
    response: str              # lo completan los nodos
    route: str
    retrieved_docs: list[dict]
    ticket_id: int | None


def eco(estado: Estado) -> dict:
    """Un nodo devuelve SOLO las claves que cambia. En el TP: clasificar, recuperar, generar, tickets..."""
    return {"response": estado["prompt"], "route": "eco"}


def construir_grafo(cfg):
    g = StateGraph(Estado)
    g.add_node("eco", eco)
    g.add_edge(START, "eco")
    g.add_edge("eco", END)
    return g.compile()
```

En el `lifespan`:

```python
@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    app.state.cfg = configuracion()                 # si falta configuración, no arranca
    try:
        app.state.grafo = construir_grafo(app.state.cfg)
    except Exception as err:                        # p. ej., el índice no corresponde al modelo de embeddings
        app.state.grafo = None                      # vivo pero NO listo: /ready responde 503
        print("No listo:", err)
    yield
```

Y en el endpoint:

```python
@app.post("/predict", response_model=PredictSalida, response_model_exclude_none=True)
def predict(entrada: PredictEntrada, request: Request, cliente: str = Depends(cliente_autenticado)):
    grafo = request.app.state.grafo
    if grafo is None:
        raise HTTPException(503, "El servicio no está listo.")

    final = grafo.invoke({                                       # estado inicial
        "user": entrada.user,
        "prompt": entrada.prompt,
        "history": [m.model_dump() for m in entrada.history],    # de modelos Pydantic a diccionarios
    })

    state = None
    if entrada.debug:          # solo lo que sirve para depurar: nunca el system prompt ni secretos
        state = {k: final.get(k) for k in ("route", "retrieved_docs", "ticket_id")}
    return PredictSalida(response=final["response"], trace_id=request.state.trace_id, state=state)
```

Dos detalles:

- `grafo.invoke` es **bloqueante** (adentro llama al modelo): por eso `predict` es `def` y no `async def` (sección 9).
- El `history` llega del cliente: es **dato no confiable**. Se le pasa al grafo para que tenga contexto, pero los nodos lo tratan como datos (delimitado y marcado en el prompt), nunca como instrucciones.

## 15. El frontend con Streamlit

El frontend **solo habla con la API**: no importa el grafo ni tiene credenciales del proveedor del modelo. Tiene un cuadro de texto para el usuario, guarda el historial de la conversación y lo manda en cada pedido:

```python
# frontend/app.py
import os
import httpx
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:8000")
API_KEY = os.environ.get("FRONTEND_API_KEY", "")

st.title("Asistente de documentación JavaScript")
usuario = st.sidebar.text_input("Usuario", value="ana")
debug = st.sidebar.toggle("debug")

if "historial" not in st.session_state:
    st.session_state.historial = []                 # [{"role": ..., "content": ...}]

for m in st.session_state.historial:                # Streamlit re-ejecuta el script en cada interacción:
    with st.chat_message(m["role"]):                # hay que volver a dibujar la conversación
        st.markdown(m["content"])

if prompt := st.chat_input("Preguntá sobre JavaScript"):
    with st.chat_message("user"):
        st.markdown(prompt)
    r = httpx.post(f"{API_URL}/predict", timeout=120, headers={"X-API-Key": API_KEY},
                   json={"user": usuario, "prompt": prompt,
                         "history": st.session_state.historial, "debug": debug})
    datos = r.json()
    texto = datos["response"] if r.status_code == 200 else f"Error {r.status_code}: {datos.get('detail')}"
    with st.chat_message("assistant"):
        st.markdown(texto)
        st.caption(f"trace_id: {datos.get('trace_id', '-')}")
        if datos.get("state"):
            st.json(datos["state"])
    st.session_state.historial += [{"role": "user", "content": prompt},
                                   {"role": "assistant", "content": texto}]
```

- El `history` que se manda es el de **antes** de este mensaje: el mensaje nuevo va en `prompt`.
- `st.session_state` es la memoria de Streamlit entre interacciones; sin ella, el historial se perdería en cada mensaje.
- Si se cambia de usuario en medio de una conversación, conviene empezar un historial nuevo (por ejemplo, con un botón que haga `st.session_state.historial = []`).

## 16. Levantar todo junto: `start.sh`

El TP pide un `start.sh` que levante backend y frontend con un solo comando:

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
set -a; source .env; set +a                          # las variables del .env, para los dos procesos

uvicorn backend.main:app --port 8000 &               # la API, en segundo plano
PID_API=$!
trap 'kill "$PID_API"' EXIT INT TERM                 # al cortar con Ctrl+C, se apaga también la API

until curl -sf http://localhost:8000/health >/dev/null; do sleep 1; done   # esperar a que responda
echo "API: $(curl -s http://localhost:8000/ready)"   # ¿está lista? (si dice 503, ver el motivo en los logs)

streamlit run frontend/app.py                        # el frontend, en primer plano
```

Hacerlo ejecutable una vez: `chmod +x start.sh`. Después: `./start.sh`.

## 17. Todo junto: un `/predict` completo

Un archivo `app.py` con todo lo anterior y el contrato del TP: configuración desde el `.env`, autenticación, el grafo construido al arrancar (de un solo nodo, que responde con un eco) y `state` con `debug`. Para el TP se reparte en los archivos de la estructura sugerida y se reemplaza el nodo `eco` por el agente.

```python
import secrets
import uuid
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Literal, TypedDict

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


# ---------- configuración (del .env)
class Configuracion(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    api_keys: SecretStr                                      # API_KEYS=clave-frontend,clave-evaluacion

    def claves(self) -> set[str]:
        return {c.strip() for c in self.api_keys.get_secret_value().split(",") if c.strip()}


@lru_cache
def configuracion() -> Configuracion:
    return Configuracion()


# ---------- contrato
class Mensaje(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=10_000)


class PredictEntrada(BaseModel):
    user: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=4_000)
    history: list[Mensaje] = Field(default=[], max_length=30)
    debug: bool = False


class PredictSalida(BaseModel):
    response: str
    trace_id: str
    state: dict | None = None


# ---------- el grafo (en el TP: el agente)
class Estado(TypedDict, total=False):
    user: str
    prompt: str
    history: list[dict]
    response: str
    route: str
    retrieved_docs: list[dict]
    ticket_id: int | None


def eco(estado: Estado) -> dict:
    return {"response": estado["prompt"], "route": "eco"}


def construir_grafo(cfg):
    g = StateGraph(Estado)
    g.add_node("eco", eco)
    g.add_edge(START, "eco")
    g.add_edge("eco", END)
    return g.compile()


# ---------- arranque
@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    app.state.cfg = configuracion()                          # sin API_KEYS, no arranca
    try:
        app.state.grafo = construir_grafo(app.state.cfg)
    except Exception as err:
        app.state.grafo = None                               # vivo pero no listo
        print("No listo:", err)
    yield


app = FastAPI(title="Asistente JS", lifespan=ciclo_de_vida)


# ---------- middleware y errores
@app.middleware("http")
async def traza_por_pedido(request: Request, call_next):
    request.state.trace_id = uuid.uuid4().hex
    respuesta = await call_next(request)
    respuesta.headers["X-Trace-Id"] = request.state.trace_id
    return respuesta


@app.exception_handler(Exception)
async def error_inesperado(request: Request, exc: Exception):
    return JSONResponse({"detail": "Error interno."}, status_code=500)


# ---------- autenticación del cliente (frontend, evaluar.py)
def cliente_autenticado(request: Request, x_api_key: str | None = Header(default=None)) -> str:
    claves = request.app.state.cfg.claves()
    if x_api_key and any(secrets.compare_digest(x_api_key, c) for c in claves):
        return x_api_key
    raise HTTPException(401, "Falta la API key o es inválida.")


# ---------- endpoints
@app.get("/health")
def health():
    return {"estado": "ok"}


@app.get("/ready")
def ready(request: Request):
    if request.app.state.grafo is None:
        raise HTTPException(503, "No listo.")
    return {"estado": "listo"}


@app.post("/predict", response_model=PredictSalida, response_model_exclude_none=True)
def predict(entrada: PredictEntrada, request: Request, cliente: str = Depends(cliente_autenticado)):
    grafo = request.app.state.grafo
    if grafo is None:
        raise HTTPException(503, "El servicio no está listo.")
    final = grafo.invoke({"user": entrada.user, "prompt": entrada.prompt,
                          "history": [m.model_dump() for m in entrada.history]})
    state = {k: final.get(k) for k in ("route", "retrieved_docs", "ticket_id")} if entrada.debug else None
    return PredictSalida(response=final["response"], trace_id=request.state.trace_id, state=state)
```

```bash
pip install fastapi uvicorn pydantic-settings langgraph
echo "API_KEYS=clave-frontend" > .env
uvicorn app:app --reload
```

## 18. Errores frecuentes

| Síntoma | Causa | Solución |
|---|---|---|
| `Error loading ASGI app. Could not import module "app"` | Uvicorn se corre desde otra carpeta, o el nombre no coincide | Correr desde la carpeta del archivo; `uvicorn paquete.modulo:app` |
| `Address already in use` | Ya hay algo en ese puerto | Otro puerto (`--port 8001`) o cerrar el proceso anterior |
| 422 que "no debería" pasar | El JSON no coincide con el modelo (nombre de campo, tipo) | Leer el `detail`: dice qué campo y por qué |
| La API se congela con varios pedidos a la vez | Endpoint `async def` con código bloqueante (`boto3`) | Cambiarlo a `def` |
| 401 desde el frontend | El encabezado no se llama `X-API-Key` o la clave no está en la configuración | Revisar el nombre del encabezado y el `.env` |
| Los cambios no se ven | Uvicorn sin `--reload` | Reiniciarlo o usar `--reload` en desarrollo |
| `ValidationError ... api_keys Field required` al arrancar | Falta `API_KEYS` en el `.env` (o el `.env` no está en la carpeta desde donde se corre) | Completar el `.env`; correr desde la raíz del proyecto |
| `/ready` responde 503 | El grafo no se pudo construir al arrancar | Leer el motivo en los logs del arranque |
| Streamlit: `Connection refused` | La API no está levantada o `API_URL` apunta a otro puerto | Levantar la API primero (o usar `start.sh`) y revisar `API_URL` |
| El asistente "se olvida" de lo anterior | El frontend no manda el `history`, o no lo guarda en `st.session_state` | Ver la sección 15 |

## 19. Para seguir

- Documentación oficial (muy buena, con tutorial paso a paso): https://fastapi.tiangolo.com/ — en particular *Tutorial - User Guide*, *Dependencies*, *Handling Errors*, *Lifespan Events* y *Testing*.
- Pydantic: https://docs.pydantic.dev/
- pydantic-settings: https://docs.pydantic.dev/latest/concepts/pydantic_settings/
- Streamlit (chat): https://docs.streamlit.io/develop/tutorials/chat-and-llm-apps/build-conversational-apps
- En el curso: el servicio de la Clase 11 (`servicio/main.py`) y el esqueleto del TP de la Clase 12 (`backend/main.py`, `backend/api/routes.py`, `frontend/app.py`, `start.sh`).
