import qrcode from 'qrcode-generator';

const MARGIN = 4; // quiet zone, in modules

/** Draws the QR in the browser: the secret never reaches a third party (R15). */
export default function TotpQr({ uri }: { uri: string }) {
  const qr = qrcode(0, 'M');
  qr.addData(uri);
  qr.make();
  const count = qr.getModuleCount();
  let path = '';
  for (let row = 0; row < count; row++) {
    for (let column = 0; column < count; column++) {
      if (qr.isDark(row, column)) path += `M${column + MARGIN} ${row + MARGIN}h1v1h-1z`;
    }
  }
  const size = count + MARGIN * 2;
  const secret = new URL(uri).searchParams.get('secret');

  return (
    <>
      <p>Escanee el código con su aplicación de autenticación y escriba el código que muestre.</p>
      <svg
        className="qr"
        role="img"
        aria-label="Código QR para su aplicación de autenticación"
        viewBox={`0 0 ${size} ${size}`}
        shapeRendering="crispEdges"
      >
        <rect width={size} height={size} fill="#fff" />
        <path d={path} fill="#000" />
      </svg>
      <p>
        Si no puede escanearlo, escriba esta clave: <code className="secret">{secret}</code>
      </p>
    </>
  );
}
