import { lazy, Suspense } from "react";
import { Center, Loader } from "@mantine/core";
import LandingPage from "../pages/LandingPage";
import BookingPage from "../pages/BookingPage";
import LoginPage from "../pages/LoginPage";
import PageTransition from "../components/layout/PageTransition";

// The map library is large, so only the two map pages download it.
const AiMapView = lazy(() => import("../pages/AiMapView"));
const AiItinerary = lazy(() => import("../pages/AiItinerary"));

const loading = (
  <Center h="100vh">
    <Loader />
  </Center>
);

const appRoutes = [
  {
    path: "/",
    element: (
      <PageTransition>
        <LandingPage />
      </PageTransition>
    ),
  },
  {
    path: "/login",
    element: (
      <PageTransition>
        <LoginPage />
      </PageTransition>
    ),
  },
  {
    path: "/map",
    element: (
      <PageTransition>
        <Suspense fallback={loading}>
          <AiMapView />
        </Suspense>
      </PageTransition>
    ),
  },
  {
    path: "/ai-itinerary",
    element: (
      <PageTransition>
        <Suspense fallback={loading}>
          <AiItinerary />
        </Suspense>
      </PageTransition>
    ),
  },
  {
    path: "/booking",
    element: (
      <PageTransition>
        <BookingPage />
      </PageTransition>
    ),
  },
];

export default appRoutes;
