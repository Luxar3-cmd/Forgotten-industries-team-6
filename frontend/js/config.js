// Configuración del frontend.
// Por defecto usa datos de ejemplo (mocks), porque el backend todavía no existe.
// Para usar el backend real: abre la app con ?mock=0 (y ?api=http://host:puerto si no es el de abajo).
const params = new URLSearchParams(location.search);

export const USAR_MOCK = params.get('mock') !== '0';
export const API_URL = params.get('api') || 'http://localhost:8001'; // el backend (puerto 8001, ver backend/README.md)

// Fondo del mapa de la ruta: teselas de OpenStreetMap. Su servidor público es para uso moderado
// (https://operations.osmfoundation.org/policies/tiles/); para producción conviene un proveedor con plan propio.
export const TILES_URL = params.get('tiles') || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
export const TILES_ATRIBUCION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
