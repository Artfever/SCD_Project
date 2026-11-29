import { Link } from 'react-router-dom';

export function ErrorMessage({ message }: { message?: string | null }) {
  if (!message) return null;
  // The gateway answers with this exact detail when a run needs a profile first
  const needsProfile = message === 'profile required';
  return (
    <p className="alert error" role="alert">
      {needsProfile ? (
        <>
          Save your profile first. <Link to="/profile">Go to profile</Link>
        </>
      ) : (
        message
      )}
    </p>
  );
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <p className="loading" role="status">
      {label}…
    </p>
  );
}
