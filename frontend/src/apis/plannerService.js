/**
 * Planner Service - Trip Planning and Optimization API
 * Handles plan creation, optimization, and route management
 */

import apiHelper from "../utils/apiHelper";
import { apiUrls } from "../utils/constants";

/**
 * Create a new plan
 * @param {Object} planData - Plan data
 * @returns {Promise<Object>} Created plan
 */
export const createPlannerPlan = async (planData) => {
  const { title, places = [] } = planData;

  const request = {
    title,
    places: places.map((place) => ({
      place_id: place.place_id || place.id,
      name: place.name,
      lat: place.lat,
      lng: place.lng,
      category: place.category,
    })),
  };

  const response = await apiHelper.post(
    `${apiUrls.planner.create}`,
    request
  );

  return response;
};

/**
 * Get user's plans
 * @returns {Promise<Array>} List of plans
 */
export const getUserPlans = async () => {
  const response = await apiHelper.get(
    `${apiUrls.planner.getUserPlans}`
  );
  return response;
};

/**
 * Get a specific plan
 * @param {string} planId - Plan ID
 * @returns {Promise<Object>} Plan details
 */
export const getPlan = async (planId) => {
  const response = await apiHelper.get(
    `${apiUrls.planner.get(planId)}`
  );
  return response;
};

/**
 * Delete a plan
 * @param {string} planId - Plan ID
 * @returns {Promise<Object>} Delete result
 */
export const deletePlannerPlan = async (planId) => {
  const response = await apiHelper.delete(
    `${apiUrls.planner.delete(planId)}`
  );
  return response;
};

/**
 * Add a place to a plan
 * @param {string} planId - Plan ID
 * @param {Object} placeData - Place data
 * @returns {Promise<Object>} Add result
 */
export const addPlaceToPlan = async (planId, placeData) => {
  const request = {
    place_id: placeData.place_id || placeData.id,
    name: placeData.name,
    lat: placeData.lat,
    lng: placeData.lng,
    category: placeData.category,
  };

  const response = await apiHelper.post(
    `${apiUrls.planner.add(planId)}`,
    request
  );

  return response;
};

/**
 * Remove a place from a plan
 * @param {string} planId - Plan ID
 * @param {string} itemId - Item ID to remove
 * @returns {Promise<Object>} Remove result
 */
export const removePlaceFromPlan = async (planId, itemId) => {
  const response = await apiHelper.delete(
    `${apiUrls.planner.remove(planId, itemId)}`
  );
  return response;
};

/**
 * Reorder places in a plan
 * @param {string} planId - Plan ID
 * @param {Array<string>} order - New order of item IDs
 * @returns {Promise<Object>} Reorder result
 */
export const reorderPlan = async (planId, order) => {
  const request = { order };

  const response = await apiHelper.post(
    `${apiUrls.planner.reorder(planId)}`,
    request
  );

  return response;
};

/**
 * Optimize a plan's route
 * @param {string} planId - Plan ID
 * @returns {Promise<Object>} Optimized plan with routes
 */
export const optimizePlan = async (planId) => {
  const response = await apiHelper.post(
    `${apiUrls.planner.optimize(planId)}`
  );

  return response;
};

/**
 * Replace a place in a plan
 * @param {string} planId - Plan ID
 * @param {string} itemId - Item ID to replace
 * @param {Object} newPlaceData - New place data
 * @returns {Promise<Object>} Replace result
 */
export const replacePlaceInPlan = async (planId, itemId, newPlaceData) => {
  const request = {
    place_id: newPlaceData.place_id || newPlaceData.id,
    name: newPlaceData.name,
    lat: newPlaceData.lat,
    lng: newPlaceData.lng,
    category: newPlaceData.category,
  };

  const response = await apiHelper.post(
    `${apiUrls.planner.replace(planId, itemId)}`,
    request
  );

  return response;
};

// Export all functions
export default {
  createPlannerPlan,
  getUserPlans,
  getPlan,
  deletePlannerPlan,
  addPlaceToPlan,
  removePlaceFromPlan,
  reorderPlan,
  optimizePlan,
  replacePlaceInPlan,
};
