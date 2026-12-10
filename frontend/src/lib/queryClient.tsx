import { QueryClient } from "@tanstack/react-query";

// One client for the whole app; export it so a future auth layer can clear cached data at
// session boundaries.
export const queryClient = new QueryClient();
