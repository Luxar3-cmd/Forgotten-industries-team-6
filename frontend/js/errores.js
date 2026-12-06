// Error con la forma del contrato: { error: { codigo, mensaje } } y, si faltan datos, campos.
export class ApiError extends Error {
  constructor({ status = 0, codigo = 'desconocido', mensaje = 'Algo falló.', campos = [] } = {}) {
    super(mensaje);
    this.status = status;
    this.codigo = codigo;
    this.campos = campos;
  }
}
