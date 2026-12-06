// El camión que se usa hoy: el principal, o el primero si no hay principal.
export const focoCamion = (perfil) => {
  const camiones = perfil?.camiones || [];
  return camiones.find((c) => c.es_principal) || camiones[0] || null;
};

export const nombreCamion = (c) => [c?.alias, c?.marca, c?.modelo].filter(Boolean).join(' · ') || 'tu camión';
