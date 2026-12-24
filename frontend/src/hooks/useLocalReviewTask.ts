"use client";
import { useEffect, useRef } from 'react';
import { getCredentialGeneration } from '@/lib/auth-session';
import { capturePrivateTask } from '@/lib/private-task';
import { useAuthStore } from '@/stores/authStore';

/** A private local read/export is bound to its mounted account and original credentials. */
export function useLocalReviewTask() {
  const user = useAuthStore(s => s.user);
  const owner = useRef({id: user?.id, role: user?.role, generation: getCredentialGeneration()}).current;
  const alive = useRef(true);
  useEffect(() => {alive.current = true; return () => {alive.current = false;};}, []);
  return () => {
    const task = capturePrivateTask();
    const guard = () => {
      const live = useAuthStore.getState();
      if (!alive.current || task.generation !== owner.generation || !live.isAuthenticated || !live.user
          || live.user.id !== owner.id || live.user.role !== owner.role || !['GERENTE', 'SUPERADMIN'].includes(live.user.role))
        throw Error('Sesión de revisión cambiada.');
      task.assertCurrent();
    };
    guard(); return guard;
  };
}
