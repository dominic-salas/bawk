package app.bawk.voice.service

import android.service.quicksettings.Tile
import android.service.quicksettings.TileService

/** A tile in quick settings that starts and finishes dictation, for when the bubble is hidden or out of reach. */
class TalkTile : TileService() {
    override fun onStartListening() {
        qsTile?.apply {
            state = if (BawkService.running.value == null) Tile.STATE_UNAVAILABLE else Tile.STATE_INACTIVE
            updateTile()
        }
    }

    override fun onClick() {
        BawkService.running.value?.toggle()
    }
}
