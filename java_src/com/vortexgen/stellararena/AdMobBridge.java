package com.vortexgen.stellararena;

import android.app.Activity;
import androidx.annotation.NonNull;
import com.google.android.gms.ads.AdError;
import com.google.android.gms.ads.AdRequest;
import com.google.android.gms.ads.FullScreenContentCallback;
import com.google.android.gms.ads.LoadAdError;
import com.google.android.gms.ads.MobileAds;
import com.google.android.gms.ads.OnUserEarnedRewardListener;
import com.google.android.gms.ads.interstitial.InterstitialAd;
import com.google.android.gms.ads.interstitial.InterstitialAdLoadCallback;
import com.google.android.gms.ads.rewarded.RewardItem;
import com.google.android.gms.ads.rewarded.RewardedAd;
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback;

public class AdMobBridge {
    private static volatile boolean initialized = false;
    private static volatile RewardedAd rewardedAd = null;
    private static volatile InterstitialAd interstitialAd = null;
    private static volatile boolean rewardEarned = false;
    private static volatile boolean adClosed = false;

    public static void init(final Activity activity) {
        if (initialized || activity == null) return;
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    MobileAds.initialize(activity);
                    initialized = true;
                } catch (Exception ignored) {}
            }
        });
    }

    public static void loadRewarded(final Activity activity, final String unitId) {
        if (activity == null) return;
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                AdRequest req = new AdRequest.Builder().build();
                RewardedAd.load(activity, unitId, req, new RewardedAdLoadCallback() {
                    @Override
                    public void onAdLoaded(@NonNull RewardedAd ad) { rewardedAd = ad; }
                    @Override
                    public void onAdFailedToLoad(@NonNull LoadAdError err) { rewardedAd = null; }
                });
            }
        });
    }

    public static boolean isRewardedReady() { return rewardedAd != null; }
    public static boolean isRewardEarned() { return rewardEarned; }
    public static boolean isAdClosed() { return adClosed; }

    public static boolean showRewarded(final Activity activity) {
        if (activity == null || rewardedAd == null) return false;
        rewardEarned = false;
        adClosed = false;
        final RewardedAd ad = rewardedAd;
        rewardedAd = null;
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                ad.setFullScreenContentCallback(new FullScreenContentCallback() {
                    @Override
                    public void onAdDismissedFullScreenContent() { adClosed = true; }
                    @Override
                    public void onAdFailedToShowFullScreenContent(@NonNull AdError err) { adClosed = true; }
                });
                ad.show(activity, new OnUserEarnedRewardListener() {
                    @Override
                    public void onUserEarnedReward(@NonNull RewardItem item) { rewardEarned = true; }
                });
            }
        });
        return true;
    }

    public static void loadInterstitial(final Activity activity, final String unitId) {
        if (activity == null) return;
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                AdRequest req = new AdRequest.Builder().build();
                InterstitialAd.load(activity, unitId, req, new InterstitialAdLoadCallback() {
                    @Override
                    public void onAdLoaded(@NonNull InterstitialAd ad) { interstitialAd = ad; }
                    @Override
                    public void onAdFailedToLoad(@NonNull LoadAdError err) { interstitialAd = null; }
                });
            }
        });
    }

    public static void showInterstitial(final Activity activity) {
        if (activity == null || interstitialAd == null) return;
        final InterstitialAd ad = interstitialAd;
        interstitialAd = null;
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() { ad.show(activity); }
        });
    }
}
