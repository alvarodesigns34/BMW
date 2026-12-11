# BMW M 1000 RR — modelo 3D y simulador de conducción

Modelo 3D de una **BMW M 1000 RR** construido íntegramente con scripts de Python para Blender (`bpy`), renders de presentación en Cycles y un **simulador de conducción en circuito** que funciona en el navegador (Three.js + física propia).

**Jugar en línea:** https://alvarodesigns34.github.io/BMW/

> Proyecto de aficionado, sin afiliación con BMW AG. BMW, M y sus logotipos son marcas de BMW AG; aquí se usan solo con fines ilustrativos. Los patrocinadores del circuito son ficticios. La física es una aproximación para juego, documentada en [`docs/REFERENCE.md`](docs/REFERENCE.md); no es un modelo validado.

![Delantera 3/4](renders/01_front34.jpg)

| | | |
|---|---|---|
| ![Trasera 3/4](renders/02_rear34.jpg) | ![Perfil](renders/03_side.jpg) | ![Frontal](renders/04_front_close.jpg) |
| ![Motor](renders/05_engine.jpg) | ![Estudio](renders/06_studio.jpg) | ![Simulador](docs/screenshots/05_chase_camera.png) |

---

## Contenido

| Carpeta | Qué contiene |
|---|---|
| `blender/lib/` | Utilidades: geometría paramétrica (`geom.py`), biblioteca de materiales PBR (`mats.py`), texturas procedurales (`textures.py`). |
| `blender/bike/` | La moto: cotas de referencia (`dims.py`), ruedas, chasis y suspensiones, motor, escape, radiador y cadena, carrocería, manillar y tablero, y el ensamblado con pivotes (`build_bike.py`). |
| `blender/render/studio.py` | Estudio de presentación (ciclorama, iluminación de área, cámaras con profundidad de campo) y render de las 6 vistas en Cycles. |
| `blender/track/` | Circuito: trazado y datos de pista (`layout.py`) y construcción del escenario completo (`build_track.py`). |
| `blender/export/export_web.py` | Exportación a glTF para la web (moto con jerarquía articulada, circuito con instancing) y `track.json` para la física. |
| `web/` | El simulador (HTML/CSS/JS sin empaquetador; Three.js r187 incluido en `web/vendor/`). |
| `web/js/sim/` | Física, motor y caja de cambios, pista, cronometraje y autopiloto, en JavaScript puro y testeable con Node. |
| `tests/` | Pruebas de física con `node --test` y prueba E2E con Playwright (`tests/e2e/play.mjs`). |
| `renders/` | Renders finales de Cycles (1920 × 1080). |
| `assets/textures/` | Texturas generadas por `textures.py`. |
| `docs/` | Referencia técnica y fuentes (`REFERENCE.md`) y capturas de las pruebas (`screenshots/`). |

## Controles

| Acción | Teclado | Mando |
|---|---|---|
| Acelerar | **W** / **↑** | Gatillo derecho |
| Freno delantero (con reparto parcial al trasero) | **S** / **↓** | Gatillo izquierdo |
| Freno trasero / frenada adicional | **Espacio** | X / □ |
| Inclinar / girar a la izquierda | **A** / **←** | Stick izquierdo |
| Inclinar / girar a la derecha | **D** / **→** | Stick izquierdo |
| Subir marcha | **Shift** o **E** | RB |
| Bajar marcha | **Ctrl** o **Q** | LB |
| Cambiar de cámara | **C** | Y / △ |
| Reiniciar la moto en la pista | **R** | Back |
| Telemetría | **T** | — |
| Mirar atrás | **B** (mantener) | — |
| Pausa | **P** / **Esc** | Start |
| Silenciar | **M** | — |

Todas las teclas se pueden cambiar en **Ajustes y controles** (se guardan en el navegador). En algunos navegadores, la combinación **Ctrl + W** cierra la pestaña: si aceleras con W, usa **Q** para reducir o cambia la tecla.

**Cámaras:** persecución, persecución cercana, primera persona (casco), cockpit/tablero (con el TFT funcionando) y cinemática de TV.

**Ajustes:** calidad gráfica (baja/media/alta), desenfoque de velocidad, bloom, ABS Pro, DTC, control de wheelie, cambio automático y volumen.

## Cómo se conduce

- Las teclas de dirección piden **inclinación**, no giran el manillar directamente: un «piloto virtual» calcula el ángulo de manillar y por eso aparece el contramanillar. Cuanto más rápido, más se tarda en inclinar.
- La salida es con semáforo de cinco luces. Se puede acelerar en la parrilla; el embrague de salida es automático.
- La primera vuelta empieza al cruzar la línea de meta. Los tres sectores se colorean (morado = mejor sector). Una vuelta deja de ser válida si se sale de los límites de pista más de 1 s, si hay caída o si se reinicia la moto.
- Con las ayudas desactivadas se puede caer por frenar inclinado o por hacer caballito con demasiado gas.

## Ejecutar en local

Requisitos: Node.js ≥ 18 y un navegador con WebGL 2.

```bash
npm install
```

```bash
npm run serve
```

Abre http://localhost:8080/. (Abrir `web/index.html` directamente desde el disco no funciona: los módulos y los `.glb` necesitan un servidor HTTP.)

## Reconstruir los assets desde Blender

No hace falta la aplicación Blender: basta el módulo `bpy` de PyPI (Python 3.13).

```bash
python3.13 -m venv /opt/bpyenv && /opt/bpyenv/bin/pip install bpy pillow numpy
```

```bash
BPY_PYTHON=/opt/bpyenv/bin/python bash tools/build_assets.sh
```

Esto genera las texturas, construye la moto y el circuito, los exporta a glTF (`build/raw/`) y los comprime para la web con `gltf-transform` (meshopt + WebP) en `web/assets/`.

Otros comandos útiles:

```bash
/opt/bpyenv/bin/python blender/bike/build_bike.py assets/blend/bmw_m1000rr.blend
```

```bash
/opt/bpyenv/bin/python blender/render/studio.py --quality final
```

```bash
/opt/bpyenv/bin/python blender/render/studio.py --quality preview --views front34,side
```

El render final (1920 × 1080, 128 muestras con eliminación de ruido OIDN) tarda unos minutos por vista en CPU y guarda además `assets/blend/studio_presentation.blend`.

## Pruebas

```bash
npm test
```

Pruebas de física y del circuito (Node): velocidad máxima, aceleración, frenada, contramanillar y relación inclinación–radio, control de wheelie, ABS en curva, colisión contra barreras, reinicio, continuidad del trazado y dos vueltas completas con el autopiloto.

```bash
npm run e2e
```

Prueba de extremo a extremo con Playwright/Chromium sobre la aplicación real: carga, pantalla de inicio, reasignación de teclas, galería, semáforo de salida, **cada control** (acelerar, frenar delante y detrás, inclinar a ambos lados, subir y bajar marcha), las cinco cámaras, telemetría, pausa, reinicio, contacto suave y choque fuerte contra la barrera con recolocación automática, dos vueltas cronometradas y vuelta al menú. Guarda capturas en `docs/screenshots/`.

## Arquitectura técnica

### Modelo 3D (Blender, Python)
- **Unidades reales**, eje X hacia delante, eje trasero en el origen. Las cotas salen de `blender/bike/dims.py` (ver la tabla de fuentes en `docs/REFERENCE.md`).
- **Carrocería**: superficies paramétricas S(x, θ) con secciones superelípticas interpoladas (PCHIP). Cada panel es una ventana (x, θ) de la misma superficie, así que los paneles encajan con juntas de 4 mm. Recorte automático por el arco de la rueda delantera. Adhesivos conformes desplazados sobre la normal. Huecos de los faros por booleanas y colocación por *ray-casting* (BVH).
- **Mecánica**: llantas de carbono con radios lofteados, discos flotantes de 320 mm con 72 agujeros, bobinas y araña, pinzas radiales, horquilla invertida, basculante con refuerzo, amortiguador con muelle, cadena calculada sobre las tangentes reales de piñón (17) y corona (46), motor, colectores 4-en-1 con silenciador de titanio, radiador, latiguillos y tablero TFT.
- **Piezas móviles con pivotes correctos**: `Chassis → Steering` (eje de dirección real, 23,9°) `→ ForkSlider` (desliza por el eje) `→ FrontWheelSpin`, y `Chassis → Swingarm` (pivote real) `→ RearWheelSpin`.
- **Materiales PBR** (Principled BSDF): pintura con barniz (clearcoat) y suciedad sutil en la rugosidad, carbono con trama 2×2 y mapa de normales, aluminio cepillado, titanio con tinte térmico, goma de neumático con dibujo y rotulado en el flanco, cristal, LEDs emisivos, Alcantara con *sheen*.

### Simulador (navegador)
- `web/js/sim/` — física a 240 Hz con paso fijo (ver `docs/REFERENCE.md` para ecuaciones y aproximaciones), cronometraje por sectores, autopiloto (usa las mismas entradas que el jugador).
- `web/js/scene.js` — renderizador WebGL 2, cielo físico (Preetham), iluminación basada en imagen generada a partir del cielo (PMREM), sol con sombras que siguen a la moto, niebla de distancia, *bloom* para luces y desenfoque radial de velocidad, tres niveles de calidad.
- `web/js/bike.js` — anima la jerarquía importada: inclinación, guiñada, pendiente del asfalto, caballito/stoppie sobre la huella correcta, hundimiento de horquilla y basculante resuelto para que las ruedas sigan apoyadas, giro de dirección sobre su eje y ruedas; dibuja en tiempo real la pantalla TFT; cambia al LOD lejano.
- `web/js/cameras.js`, `hud.js`, `audio.js` (motor de 4 cilindros sintetizado con WebAudio: frecuencia de encendido = rpm/60 × 2, admisión, viento, neumáticos, cambios y golpes), `input.js` (teclado reasignable y mando).

### Rendimiento
Descarga total ≈ 7 MB. LOD para la moto, instancing en GPU para los elementos repetidos del circuito, geometría del circuito unida por material, sombras en un volumen pequeño que sigue a la moto, física desacoplada del render (paso fijo con acumulador), sombreadores compilados antes de mostrar la escena. El contador de FPS, llamadas de dibujo y triángulos está en la telemetría (**T**).

## Limitaciones conocidas

- La forma del carenado, depósito, colín y motor es una interpretación a partir de fotografías; no es la geometría CAD de BMW.
- No hay piloto modelado.
- La física es simplificada (ver `docs/REFERENCE.md`): sin modelo de neumático con deriva, sin giroscopía explícita, sin temperatura ni desgaste. Sirve para conducir con sensaciones coherentes, no para predecir tiempos reales.
- El embrague de salida es automático.
- El sonido es sintético, no grabado.
- Las pruebas E2E se ejecutan con renderizado por software (SwiftShader), así que los FPS medidos ahí no son representativos de una GPU real.

## Licencia

Código bajo licencia MIT (ver `LICENSE`). Three.js (incluido en `web/vendor/three/`) tiene su propia licencia MIT. Las marcas BMW y M pertenecen a BMW AG.
