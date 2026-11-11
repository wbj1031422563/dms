import { defineStore } from 'pinia';

export const usePortalOverlay = defineStore('portalOverlay', {
	state: () => ({ guideBusy: false }),
});
