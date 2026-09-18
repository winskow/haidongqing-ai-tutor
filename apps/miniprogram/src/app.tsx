import type { PropsWithChildren } from 'react';
import { AppErrorBoundary } from '@/components/AppErrorBoundary';
import './app.css';

export default function App({ children }: PropsWithChildren) {
  return <AppErrorBoundary>{children}</AppErrorBoundary>;
}
