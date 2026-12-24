import type { FeatureState } from '@/lib/navigation'
import type { FeatureName } from '@/services/app'
import { useAppMode } from './useAppMode'

/**
 * Whether an optional part of the app is installed, from the backend's status. While 'unknown', show
 * nothing about it and request nothing from it; a failed status read keeps the last known answer.
 */
export function useFeature(name: FeatureName): FeatureState {
  return useAppMode().features[name]
}
