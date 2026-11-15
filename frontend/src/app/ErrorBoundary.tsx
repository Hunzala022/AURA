import { Component, ErrorInfo, ReactNode } from 'react';
import { Button } from '@/components/primitives/Button/Button';
import { AlertTriangle, RotateCcw } from 'lucide-react';

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  error?: Error;
}

export class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
  };

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('Uncaught error caught by A.U.R.A. ErrorBoundary:', error, errorInfo);
  }

  public render() {
    if (this.state.hasError) {
      return (
        <div className="h-screen w-screen flex flex-col items-center justify-center p-6 bg-surface-base text-text-primary text-center">
          <div className="p-4 rounded-full bg-status-danger-bg text-status-danger border border-status-danger-border mb-4">
            <AlertTriangle className="w-8 h-8" />
          </div>
          <h1 className="text-lg font-bold text-text-primary mb-1">
            Application Surface Error
          </h1>
          <p className="text-xs text-text-secondary max-w-md mb-4">
            The frontend interface encountered an unexpected rendering error. Your local backend and encrypted data remain intact and safe.
          </p>
          <div className="p-3 rounded bg-surface-sunken border border-border-subtle max-w-lg text-[11px] font-mono text-status-danger mb-4 overflow-auto max-h-32">
            {this.state.error?.message || 'Unknown runtime error'}
          </div>
          <Button
            variant="primary"
            onClick={() => window.location.reload()}
            leftIcon={<RotateCcw className="w-4 h-4" />}
          >
            Reload Interface
          </Button>
        </div>
      );
    }

    return this.props.children;
  }
}
