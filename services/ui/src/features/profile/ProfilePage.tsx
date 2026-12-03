import { useState } from 'react';
import type { Profile, ProfileFields } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { useLoad, useSubmit } from '../../components/hooks';
import { Page } from '../../components/Page';
import { useToast } from '../../components/Toast';
import { DEFAULT_PROFILE, ProfileForm } from './ProfileForm';

export function ProfilePage() {
  const gateway = useGateway();
  const stored = useLoad(() => gateway.profile(), 'profile');
  const [saved, setSaved] = useState<Profile | null>(null);
  const { submit, busy, error } = useSubmit();
  const toast = useToast();
  const profile = saved ?? stored.data;
  // 404 means no profile has been saved yet
  const missing = stored.status === 404;

  const save = (fields: ProfileFields) =>
    void submit(async () => {
      setSaved(await gateway.saveProfile(fields));
      toast('Profile saved');
    });

  return (
    <Page
      title="Your profile"
      intro="Verdicts depend on it: the same idea can be a GO for one student and not for another."
      narrow
    >
      {stored.loading && <Loading shape="card" />}
      {!missing && <ErrorMessage message={stored.error} />}
      {missing && !saved && <p className="alert info">No profile yet. Fill this in to start.</p>}
      {(profile || missing) && (
        <ProfileForm initial={profile ?? DEFAULT_PROFILE} busy={busy} onSave={save} />
      )}
      <ErrorMessage message={error} />
      <p role="status" className="muted">
        {saved && `Saved. Profile version ${saved.version}.`}
      </p>
    </Page>
  );
}
