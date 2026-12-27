import { type FormEvent, useState } from 'react';

type Props = {
  busy: boolean;
  onSubmit: (email: string, password: string) => void;
};

export default function PasswordForm({ busy, onSubmit }: Props) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(email, password);
  }

  return (
    <form onSubmit={submit}>
      <label htmlFor="email">Correo institucional</label>
      <input
        id="email"
        type="email"
        autoComplete="username"
        maxLength={254}
        required
        value={email}
        onChange={(event) => setEmail(event.target.value)}
      />
      <label htmlFor="password">Contraseña</label>
      <input
        id="password"
        type="password"
        autoComplete="current-password"
        maxLength={256}
        required
        value={password}
        onChange={(event) => setPassword(event.target.value)}
      />
      <button type="submit" disabled={busy}>
        Continuar
      </button>
    </form>
  );
}
