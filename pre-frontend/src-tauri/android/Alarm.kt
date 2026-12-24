package vn.edu.hcmut.traceon

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRouting
import android.media.AudioTrack
import android.os.Handler
import android.os.Looper
import android.util.Base64
import android.webkit.JavascriptInterface

/**
 * Plays the scam warning's sound (src/phone/alarm.ts); a web page can't choose where its sound goes.
 * Loud: on the phone's speaker, also when headphones are connected. Otherwise only where the
 * subscriber hears it, so that the caller isn't tipped off: in the headphones, or one soft round in
 * the earpiece, or nothing during a speakerphone call. build.rs copies this file into the generated
 * Android project.
 */
class Alarm(private val context: Context) {
  private var track: AudioTrack? = null

  /** [pcm]: 16-bit mono samples in base64. [round]: how many of them make one round. */
  @JavascriptInterface
  @Synchronized
  fun play(pcm: String, rate: Int, round: Int, loud: Boolean) {
    stop()
    val manager = context.getSystemService(AudioManager::class.java)
    val outputs = manager.getDevices(AudioManager.GET_DEVICES_OUTPUTS)
    fun output(types: List<Int>) = types.firstNotNullOfOrNull { t -> outputs.firstOrNull { it.type == t } }
    val headphones = output(HEADPHONES)
    val target = when {
      loud -> output(listOf(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER))
      headphones != null -> headphones
      @Suppress("DEPRECATION") manager.isSpeakerphoneOn -> return
      else -> output(listOf(AudioDeviceInfo.TYPE_BUILTIN_EARPIECE)) ?: return
    }
    val soft = !loud && headphones == null
    var samples = Base64.decode(pcm, Base64.DEFAULT)
    if (soft) samples = samples.copyOf(minOf(samples.size, round * 2))
    track = AudioTrack.Builder()
      .setAudioAttributes(
        AudioAttributes.Builder()
          // the alarm volume is often at its maximum: too loud for headphones
          .setUsage(if (loud) AudioAttributes.USAGE_ALARM else AudioAttributes.USAGE_MEDIA)
          .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
          .build()
      )
      .setAudioFormat(
        AudioFormat.Builder()
          .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
          .setSampleRate(rate)
          .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
          .build()
      )
      .setTransferMode(AudioTrack.MODE_STATIC)
      .setBufferSizeInBytes(samples.size)
      .build()
      .apply {
        write(samples, 0, samples.size)
        preferredDevice = target
        if (!loud) {
          // Android may choose another output, or headphones may be unplugged: never the speaker then
          setVolume(0f)
          addOnRoutingChangedListener(
            AudioRouting.OnRoutingChangedListener {
              it.setVolumeOn(target, if (soft) 0.3f else 1f)
            },
            Handler(Looper.getMainLooper()),
          )
        }
        play()
      }
  }

  private fun AudioRouting.setVolumeOn(target: AudioDeviceInfo?, volume: Float) {
    (this as AudioTrack).setVolume(if (routedDevice?.id == target?.id) volume else 0f)
  }

  @JavascriptInterface
  @Synchronized
  fun stop() {
    track?.release()
    track = null
  }

  private companion object {
    // in order of choice; TYPE_BLE_HEADSET is written out because it needs Android 12
    val HEADPHONES = listOf(
      AudioDeviceInfo.TYPE_WIRED_HEADSET,
      AudioDeviceInfo.TYPE_WIRED_HEADPHONES,
      AudioDeviceInfo.TYPE_USB_HEADSET,
      AudioDeviceInfo.TYPE_BLUETOOTH_A2DP,
      26,
      AudioDeviceInfo.TYPE_BLUETOOTH_SCO,
    )
  }
}
