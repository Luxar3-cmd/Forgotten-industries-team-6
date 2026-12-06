// Configuración del frontend.
// Por defecto usa datos de ejemplo (mocks), porque el backend todavía no existe.
// Para usar el backend real: abre la app con ?mock=0 (y ?api=http://host:puerto si no es el de abajo).
const params = new URLSearchParams(location.search);

export const USAR_MOCK = params.get('mock') !== '0';
export const API_URL = params.get('api') || 'http://localhost:8000';
