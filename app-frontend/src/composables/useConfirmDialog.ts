import { reactive } from "vue";

export interface ConfirmDialogOptions {
  title: string;
  content?: string;
  confirmText?: string;
  cancelText?: string;
  showCancel?: boolean;
  tone?: "primary" | "danger";
}

export interface ConfirmDialogState {
  isOpen: boolean;
  title: string;
  content: string;
  confirmText: string;
  cancelText: string;
  showCancel: boolean;
  tone: "primary" | "danger";
}

export function useConfirmDialog() {
  const confirmState = reactive<ConfirmDialogState>({
    isOpen: false,
    title: "",
    content: "",
    confirmText: "确定",
    cancelText: "取消",
    showCancel: true,
    tone: "primary",
  });

  let pendingResolver: ((confirmed: boolean) => void) | null = null;

  const resolvePending = (confirmed: boolean) => {
    const resolver = pendingResolver;
    pendingResolver = null;
    confirmState.isOpen = false;
    if (resolver) {
      resolver(confirmed);
    }
  };

  const confirm = (options: ConfirmDialogOptions): Promise<boolean> => {
    resolvePending(false);
    confirmState.title = options.title;
    confirmState.content = options.content ?? "";
    confirmState.confirmText = options.confirmText ?? "确定";
    confirmState.cancelText = options.cancelText ?? "取消";
    confirmState.showCancel = options.showCancel !== false;
    confirmState.tone = options.tone ?? "primary";
    confirmState.isOpen = true;

    return new Promise<boolean>((resolve) => {
      pendingResolver = resolve;
    });
  };

  const handleConfirm = () => {
    resolvePending(true);
  };

  const handleCancel = () => {
    resolvePending(false);
  };

  const resetConfirm = () => {
    resolvePending(false);
  };

  return {
    confirmState,
    confirm,
    handleConfirm,
    handleCancel,
    resetConfirm,
  };
}
