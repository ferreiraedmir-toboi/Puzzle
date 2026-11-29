/** Fluxo Web Push VAPID otimizado para iOS 16.4+ (somente modo standalone + gesto do usuário). */

import { isStandalone, showToast, urlBase64ToUint8Array } from './utils.js';

export function setupPushUI(getIndexData) {
  const standalonePanel = document.getElementById('push-standalone-panel');
  const safariNotice = document.getElementById('push-safari-notice');
  const btnEnable = document.getElementById('btn-enable-push');
  const statusMsg = document.getElementById('push-status-msg');
  const subBox = document.getElementById('push-subscription-box');
  const subPre = document.getElementById('push-sub-json');
  const btnCopy = document.getElementById('btn-copy-sub');

  const standalone = isStandalone();
  if (standalone) {
    standalonePanel.classList.remove('hidden');
    safariNotice.classList.add('hidden');
  } else {
    standalonePanel.classList.add('hidden');
    safariNotice.classList.remove('hidden');
  }

  async function refreshCurrentSubscription() {
    if (!standalone) return;
    if (!('Notification' in window) || !('serviceWorker' in navigator) || !('PushManager' in window)) {
      statusMsg.textContent = 'Web Push não suportado neste navegador. No iPhone, atualize para iOS 16.4+ e abra pela Tela de Início.';
      btnEnable.disabled = true;
      return;
    }

    if (Notification.permission === 'denied') {
      statusMsg.textContent = 'Notificações bloqueadas nos Ajustes do iPhone. Libere em Ajustes > Notificações > Puzzle Diário.';
      return;
    }

    try {
      const reg = await navigator.serviceWorker.ready;
      const existing = await reg.pushManager.getSubscription();
      if (existing) {
        statusMsg.textContent = 'Avisos às 06:30 ativados neste dispositivo ✓';
        btnEnable.textContent = 'Avisos ativos (atualizar assinatura)';
        subPre.textContent = JSON.stringify(existing.toJSON(), null, 2);
        subBox.classList.remove('hidden');
      } else {
        statusMsg.textContent = 'Toque no botão acima para permitir o aviso matinal às 06:30.';
      }
    } catch (_e) {
      statusMsg.textContent = 'Aguardando Service Worker ficar pronto…';
    }
  }

  // Permissão pedida EXCLUSIVAMENTE após o toque do usuário
  btnEnable.addEventListener('click', async () => {
    if (!('Notification' in window) || !('PushManager' in window)) {
      showToast('Web Push indisponível neste dispositivo.');
      return;
    }

    const permission = await Notification.requestPermission();
    if (permission !== 'granted') {
      statusMsg.textContent = 'Permissão não concedida. Você pode tentar novamente quando quiser.';
      showToast('Permissão de notificação recusada.');
      return;
    }

    const indexData = getIndexData();
    const pushCfg = (indexData && indexData.push) || {};
    const vapidPublicKey = (pushCfg.vapid_public_key || '').trim();

    if (!vapidPublicKey) {
      statusMsg.textContent =
        'Permissão concedida! Falta configurar VAPID_PUBLIC_KEY em data/config.json (ou GitHub Secrets) para gerar a assinatura Web Push.';
      showToast('Configure VAPID_PUBLIC_KEY no repositório.');
      return;
    }

    try {
      const reg = await navigator.serviceWorker.ready;
      let sub = await reg.pushManager.getSubscription();
      if (!sub) {
        sub = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlBase64ToUint8Array(vapidPublicKey),
        });
      }

      const subJson = sub.toJSON();
      subPre.textContent = JSON.stringify(subJson, null, 2);
      subBox.classList.remove('hidden');

      // Se um endpoint opcional de inscrição estiver configurado, envia automaticamente
      if (pushCfg.subscribe_endpoint) {
        try {
          const resp = await fetch(pushCfg.subscribe_endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(subJson),
          });
          if (resp.ok) {
            statusMsg.textContent = 'Avisos às 06:30 ativados e sincronizados automaticamente ✓';
            showToast('Avisos ativados!');
            return;
          }
        } catch (_e) {
          // Cai para modo manual sem backend
        }
      }

      statusMsg.textContent = 'Assinatura gerada! Copie o JSON abaixo para o Secret PUSH_SUBSCRIPTIONS_JSON.';
      showToast('Assinatura Web Push pronta!');
    } catch (err) {
      statusMsg.textContent = `Não foi possível assinar Web Push: ${err.message}`;
      showToast('Erro ao registrar Push.');
    }
  });

  btnCopy.addEventListener('click', async () => {
    const text = subPre.textContent || '';
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      showToast('Assinatura copiada!');
    } catch (_e) {
      showToast('Selecione e copie o bloco JSON manualmente.');
    }
  });

  refreshCurrentSubscription();
  return { refreshCurrentSubscription };
}
