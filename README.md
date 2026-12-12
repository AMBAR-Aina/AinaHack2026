# Falç

Verificació de fets en català, en temps real. Falç escolta els vídeos que mires mentre fas scroll
i et diu si el que s'hi diu és cert, enganyós o fals, amb la font. Els creadors poden passar el
guió per l'Estudi abans de publicar. Prova-ho a [fals.cat](https://fals.cat).

[![Demo de Falç](https://img.youtube.com/vi/-Sb3vQkUm6E/maxresdefault.jpg)](https://youtu.be/-Sb3vQkUm6E)

## Arquitectura

```
iOS · Android · Chrome · Estudi
        │  WebSocket /v1/live (àudio + captures) · REST /v1/fact-checks
        ▼
FastAPI ── Supabase (autenticació, Postgres)
        │
        ├─ transcripció de la veu
        ├─ triatge: es pot verificar? de quin tema?
        ├─ extracció d'afirmacions
        ├─ proves: diaris en català + cerca web
        ├─ veredicte + motiu (+ proposta de reescriptura a l'Estudi)
        └─ comprovació que la cita és a la pàgina font
```

- **Clients:** una app d'iOS (emissió de pantalla, veredicte a la Dynamic Island), una app
  d'Android que funciona al costat d'Instagram, una extensió de Chrome per a X i el web amb
  l'Estudi, en React.
- **En directe:** els mòbils envien l'àudio de l'app i una captura de pantalla per segon amb
  [el protocol en directe](docs/LIVE_PROTOCOL.md). El servidor detecta els vídeos, se salta els
  que ja ha verificat gràcies a l'empremta d'àudio i decideix què mostra el mòbil. Les captures
  només es guarden en memòria.
- **Motor de verificació:** un procés per etapes amb proveïdors intercanviables a cada pas,
  definit a `backend/src/app/fact_engine.toml`. Les afirmacions sense proves es descarten: no
  s'endevinen.
- **Capes del backend:** les dependències apunten cap a dins: `domain.py` (tipus i regles purs) ←
  un adaptador per a cada servei extern ← `application.py` (casos d'ús) ← `api.py` (rutes).
  `lint-imports` ho fa complir.
- **Desplegament:** un sol projecte de Vercel serveix l'API i el web; `main` es desplega a
  producció.

## Com executar-ho

```
make setup     # ho instal·la tot i activa el hook de pre-commit
make dev-api   # API al port 8000
make dev-web   # web a http://localhost:5173, redirigeix /v1 a l'API
make check     # format, lint, tipus i build: el mateix que la CI
```

Cal tenir uv, pnpm i make. Abans, copia `.env.example` a `.env` i omple-hi les claus.

**iOS:** `brew install xcodegen`, després `cd ios && xcodegen generate`, i executa `Fals` en un
iPhone amb iOS 27, o instal·la l'app des de [TestFlight](https://testflight.apple.com/join/x5Rkqh9f).
Per fer servir un backend local, executa `UVICORN_HOST=0.0.0.0 make dev-api` i posa `LIVE_URL` a
`ws://<IP-del-Mac-a-la-xarxa-local>:8000/v1/live`.

**Android:** `cd android && ./gradlew assembleDebug`.

## Estructura

| Ruta | Què hi ha |
| --- | --- |
| `backend/` | App de FastAPI i motor de verificació |
| `frontend/` | Web en React i l'Estudi; `src/api.ts` és el client tipat de `/v1` |
| `ios/`, `android/` | Apps de mòbil |
| `extension/` | Extensió de Chrome per a X |
| `supabase/migrations/` | Migracions SQL, aplicades en fer push a `main` |

Les normes són a l'`AGENTS.md` de cada carpeta; el flux de PR, a [CONTRIBUTING.md](CONTRIBUTING.md).
