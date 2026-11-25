import { httpApi } from './http.js';
import { openRoomSocket } from './realtime.js';
import mockBackend from '@webcam-potato/mock-backend';

const useMocks = import.meta.env.VITE_USE_MOCKS !== 'false';
const adapter = useMocks ? mockBackend : httpApi;

export const api = {
  ...adapter,
  openRoomSocket: useMocks ? adapter.openRoomSocket : openRoomSocket,
  isMock: useMocks,
};
