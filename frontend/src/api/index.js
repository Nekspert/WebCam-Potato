import { httpApi } from './http.js';
import { openRoomSocket } from './realtime.js';
import mockBackend from '@webcam-potato/mock-backend';

const useMocks = import.meta.env.VITE_USE_MOCKS !== 'false';
// Strategy: the app uses the same API contract with either the HTTP or mock implementation.
const apiStrategy = useMocks ? mockBackend : httpApi;

export const api = {
  ...apiStrategy,
  openRoomSocket: useMocks ? apiStrategy.openRoomSocket : openRoomSocket,
  isMock: useMocks,
};
