# Minimal integration patch reference

The delivered package already contains the integration in `src/server/app.py` and `src/client/index.html`. If applying only the subsystem to a newer GeoParametric3D branch, preserve the local files and apply these two integration points.

## Quart app

Add next to the other imports:

```python
from src.truckcad.routes import register_truckcad_routes
```

After constructing `app` and setting its upload limits:

```python
register_truckcad_routes(app)
```

## Client ES module

Add with the other module imports:

```javascript
import { TruckCADUI } from './js/truckcad_ui.js';
```

Before/around the existing `toolbarUI.init()` call:

```javascript
const truckcadUI = new TruckCADUI({ basePath });
truckcadUI.mount();

toolbarUI.init().then(() => {
  truckcadUI.attachToolbarButton();
  // preserve the remainder of the existing toolbar initialization callback
});
```

Do not create a second WebGL renderer. TruckCAD is a project/workflow subsystem and uses the existing GeoParametric3D viewport surface.
