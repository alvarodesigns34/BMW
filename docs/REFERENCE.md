# Referencia técnica

Este documento recoge **de dónde sale cada dato** del modelo 3D y del simulador, y **qué es aproximado**.
Convención usada también en el código (`blender/bike/dims.py`, `web/js/sim/specs.js`):

| Etiqueta | Significado |
|---|---|
| **[BMW]** | Dato técnico publicado por BMW Motorrad (ficha técnica o dossier de prensa). |
| **[calc]** | Derivado matemáticamente de datos publicados. |
| **[est]** | Estimación propia (medida sobre fotografías, práctica habitual en superbikes o calibrada para reproducir un dato publicado). BMW no publica el valor. |

## 1. Datos de la moto (BMW M 1000 RR, modelo 2025)

| Magnitud | Valor usado | Origen |
|---|---|---|
| Motor | 4 cilindros en línea, 999 cc, 80 × 49,7 mm, compresión 14,5:1 | [BMW] |
| Potencia | 156 kW (212 CV) a 14.500 rpm | [BMW] ficha NZ/UE (la ficha UK indica 160 kW) |
| Par | 113 Nm a 11.000 rpm | [BMW] |
| Régimen máximo | 15.100 rpm | [BMW] |
| Velocidad máxima | 314 km/h | [BMW] |
| Relación primaria | 1,652 | [BMW] |
| Relaciones de cambio | 2,647 / 2,091 / 1,727 / 1,500 / 1,360 / 1,261 | [BMW] |
| Secundaria | 2,706 (17/46, cadena 525) | [BMW] |
| Distancia entre ejes | 1.457 mm | [BMW] |
| Ángulo de la pipa | 66,1° (lanzamiento 23,9° respecto a la vertical) | [BMW] |
| Avance | ≈ 99,8 mm | [BMW] (dato 2023) |
| Longitud / altura | 2.085 mm / 1.228 mm | [BMW] / fichas técnicas |
| Altura de asiento | 865 mm | [BMW] |
| Peso en orden de marcha (90 % de combustible) | ≈ 194 kg | [BMW] |
| Neumáticos | 120/70 ZR17 – 200/55 ZR17 | [BMW] |
| Llantas | 3,50 × 17 – 6,00 × 17 (carbono M) | [BMW] |
| Discos | 2 × 320 mm flotantes / 220 mm | ampliamente publicado; no verificado en la ficha oficial |
| Horquilla / recorridos | 45 mm, 120 mm del. / 117 mm tras. | [BMW] (datos 2021) |
| M Winglets | 30 kg (66,1 lb) de carga aerodinámica a 300 km/h | [BMW] dossier de prensa |

Valores derivados para el modelo: radio de rueda delantera 299,9 mm y trasera 325,9 mm (llanta de 17" + perfil del neumático) **[calc]**, offset de horquilla ≈ 31 mm a partir del avance y el lanzamiento **[calc]**, posición de pivote del basculante, piñones, cadena, depósito, asiento y colín **[est]** (medidos sobre fotografías laterales a escala con la distancia entre ejes).

### Fuentes consultadas
- BMW Motorrad UK — ficha técnica M 1000 RR: https://www.bmw-motorrad.co.uk/en/models/sport/m1000rr/technicaldata.html
- BMW Motorrad Nueva Zelanda — ficha técnica: https://www.bmw-motorrad.co.nz/en/models/m/m1000rr/technicaldata.html
- BMW Motorrad USA — ficha técnica: https://www.bmwmotorcycles.com/en/models/m/m1000rr/technicaldata.html
- BMW Group PressClub, «The new BMW M 1000 RR»: https://www.press.bmwgroup.com/global/article/detail/T0404215EN/the-new-bmw-m-1000-rr
- BMW Group PressClub USA (gama 2025): https://www.press.bmwgroup.com/usa/article/detail/T0446053EN_US/bmw-motorrad-presents-the-new-bmw-m-1000-rr-bmw-s-1000-rr-bmw-m-1000-r-and-bmw-s-1000-r
- Cycle News, 2025 BMW M 1000 RR First Look: https://www.cyclenews.com/2024/10/article/2025-bmw-m-1000-rr-first-look-and-specs/
- Motorcycle Specs: https://motorcyclespecs.co.za/model/bmw/bmw-m1000rr-2025.html
- MCNews, especificaciones 2023: https://www.mcnews.com.au/2023-bmw-m-1000-rr-specifications-top-speed/

Si una cifra aparece distinta según el mercado (p. ej. la potencia en la ficha UK), se ha usado la ficha NZ/UE y se indica aquí.

## 2. Modelo de Blender: qué es fiel y qué es aproximado

**Fiel a los datos publicados:** distancia entre ejes, geometría de dirección (lanzamiento, avance, offset), medidas de llantas y neumáticos, diámetro de discos, número de dientes de piñón y corona (y por tanto la geometría de la cadena), altura de asiento, longitud total.

**Aproximado (interpretación a partir de fotografías):** la forma exacta del carenado, el depósito, el colín y el motor. Las superficies son paramétricas (secciones superelípticas interpoladas, ver `blender/bike/body.py`), no un escaneado; las proporciones globales coinciden, pero las superficies no son la geometría CAD de BMW. El motor es una representación externa (cárter, culata, tapas, admisión, escape), sin componentes internos. No hay modelo de piloto.

**Decoración:** los gráficos (logotipo circular, franjas M, «M 1000 RR») son recreaciones procedurales generadas en `blender/lib/textures.py`; BMW, M y sus logotipos son marcas de BMW AG. Los patrocinadores del circuito son inventados.

## 3. Física del simulador

`web/js/sim/` es JavaScript puro (sin Three.js) y se prueba con `node --test`. Paso fijo de **240 Hz**.

### Longitudinal
- Curva de par interpolada que pasa por los dos puntos publicados (113 Nm a 11.000 rpm y 156 kW a 14.500 rpm). Entre ellos y por debajo, la forma de la curva es **[est]**.
- Transmisión con las relaciones publicadas, rendimiento η = 0,92 **[est]**, inercia de cigüeñal y ruedas **[est]**.
- Embrague de salida automático (en la moto real lo maneja el piloto) y cambio rápido (corte de 55 ms al subir, «blip» al bajar) **[est]**. El ECU rechaza reducciones que pasarían de vueltas.
- Freno motor con embrague antirrebote (limitado al 60 % del agarre trasero) **[est]**.
- Aerodinámica: CdA = 0,35 m² **[est]**, calibrado para que la velocidad punta salga en ≈ 314 km/h con la potencia publicada; ClA = 0,0706 m² **[calc]** a partir de los 30 kg a 300 km/h de los M Winglets.
- Transferencia de carga estática + dinámica con centro de gravedad a 0,70 m del eje trasero y 0,62 m de altura (moto + piloto, 269 kg) **[est]**.
- Caballito y stoppie: rotación de cabeceo alrededor de la huella trasera o delantera con el momento de la fuerza longitudinal frente al peso.

### Lateral e inclinación
- Péndulo invertido: φ̈ = (g·sin φ − a_y·cos φ) / h_eff, con a_y = v·ψ̇.
- Guiñada cinemática por el ángulo de manillar: ψ̇ = v·tan δ·cos ε / (L·cos φ).
- «Piloto virtual»: las teclas A/D piden un ángulo de inclinación; un controlador calcula el ángulo de manillar necesario. Por eso aparece el **contramanillar** de forma natural (para inclinar a la izquierda, el manillar gira primero a la derecha). A paso de peatón se mezcla con dirección directa (pies en el suelo).
- Inclinación limitada por el agarre disponible (μ, peralte, carga aerodinámica) y por la altura libre (58°).
- **No se modelan**: efectos giroscópicos explícitos, la autoestabilidad por el avance, la deformación del neumático, la temperatura, ni la dinámica del chasis como multicuerpo. Es un modelo para juego, no validado contra telemetría real.

### Neumáticos y superficies
- Círculo de fricción por rueda: el uso lateral reduce la fuerza longitudinal disponible.
- μ (pico) **[est]**: asfalto 1,35 · pianos 1,15 · escapatoria asfaltada 1,10 · pit lane 1,20 · grava 0,45 · hierba 0,55, con resistencia a la rodadura mucho mayor en grava y hierba.
- Exceso de uso del neumático → deslizamiento acumulado → caída (delantera si se pierde el tren delantero, trasera solo si la moto va inclinada).

### Ayudas electrónicas (desactivables en Ajustes)
- **ABS Pro** (en curva): limita cada freno al agarre disponible con la inclinación actual y evita que se levante la rueda trasera.
- **DTC**: limita la fuerza motriz al agarre trasero.
- **Control de wheelie**: reduce el gas cuando la rueda delantera se levanta.
Sin ayudas, frenar fuerte inclinado provoca caída y salir a fondo en 1ª levanta la moto hasta volcar.

### Suspensión
Muelle-amortiguador lineal por eje con hundimiento estático de 32 mm y los recorridos publicados; responde a la transferencia de carga y a la rugosidad de cada superficie. Se usa para la animación (hundimiento de la horquilla, basculante) y el movimiento de la cámara; no realimenta a la física de agarre.

### Colisiones
Las barreras (guardarraíl, muros de neumáticos, muro del pit y fachada de boxes) se modelan como límites laterales a lo largo del trazado. Por debajo de 6 m/s de velocidad normal la moto rebota (restitución 0,25) y pierde velocidad; por encima se cae. Tras una caída la moto se recoloca automáticamente en la pista.

### Resultados de las pruebas automáticas (`npm test`)

| Prueba | Resultado | Referencia |
|---|---|---|
| Velocidad máxima | ≈ 313,5 km/h en 6ª a 14.385 rpm | 314 km/h [BMW] |
| 0–100 km/h | ≈ 3,2 s (control de wheelie activo) | BMW no publica la cifra; las pruebas de prensa rondan los 3 s |
| 0–200 km/h | ≈ 7,1 s | — |
| 100–0 km/h con ABS | ≈ 40 m | valor típico de una superbike con neumáticos de calle |
| 1ª a 15.100 rpm | ≈ 157 km/h | [calc] con las relaciones publicadas |
| Vuelta del autopiloto en el circuito (3,47 km) | ≈ 1:19 | — |

## 4. Circuito

«Circuito Sierra Azul» es un **trazado ficticio** de 3.467 m y 26 puntos de control (`blender/track/layout.py`), 14 m de ancho, desnivel de 16 m, curvas peraltadas hasta 4°, radio mínimo 20,6 m. Sentido horario. Incluye asfalto con trazada más oscura, líneas, pianos en relieve, escapatorias asfaltadas y de grava, guardarraíles, muros de neumáticos, vallas, publicidad, gradas con público, pit lane con muro, boxes, torre de control, paddock con camiones, pórtico de salida con semáforo, torres de iluminación, puente, puestos de comisarios, unos 3.800 árboles y montañas de fondo.

## 5. Rendimiento

- Moto: ≈ 434 k triángulos en el nivel de detalle principal y ≈ 20 % en el LOD lejano (cámara de TV). Circuito: geometría unida por material (≈ 190 llamadas de dibujo) e **instancing** en GPU (`EXT_mesh_gpu_instancing`) para árboles, postes, vallas publicitarias, camiones, etc.
- Compresión meshopt y texturas WebP (`tools/optimize_assets.sh`): ≈ 7 MB de descarga en total.
- Sombras solo en una caja que sigue a la moto; calidad gráfica en tres niveles (resolución interna, tamaño del mapa de sombras, densidad de árboles, bloom).
