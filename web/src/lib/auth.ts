export class Unauthorized extends Error {
  constructor(message = "unauthorized") {
    super(message);
    this.name = "Unauthorized";
  }
}

export function is401(err: unknown): boolean {
  return err instanceof Unauthorized;
}
