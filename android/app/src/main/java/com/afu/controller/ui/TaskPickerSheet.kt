package com.afu.controller.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.ripple
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.zIndex
import com.afu.controller.data.Capability
import com.afu.controller.data.EngineTask
import kotlin.math.roundToInt

// ---- 子任务选择面板 ----
//
// 三个游戏共用的重新设计：
//   1. 顶部：已选计数 + 全选 / 清空 + 搜索框（35 项时可以按名称/说明找）；
//   2. 下面按「分组」排（星铁：清体力及准备 / 每日实训 / 活动 / 日常领奖 / 玩法 / 资产管理），
//      每组可整体全选或取消，也可以收起；
//   3. 明方舟 / 原神的顺序有意义，保留「已选」区的长按拖动排序；
//      星铁的顺序由三月七自己决定，不显示拖拽。

@Composable
internal fun TaskPickerSheet(
    game: String,
    capability: Capability?,
    selected: List<String>,
    onConfirm: (List<String>) -> Unit,
    onDismiss: () -> Unit,
) {
    val allItems = capability?.items ?: emptyList()
    val byId = remember(allItems) { allItems.associateBy { it.id } }
    // 保持调用方传入的顺序；新增的项追加在后面
    var picked by remember { mutableStateOf(selected) }
    var query by remember { mutableStateOf("") }
    var collapsed by remember { mutableStateOf(emptySet<String>()) }
    val orderMatters = game != "starrail"

    // 已选区拖动排序（仅明方舟 / 原神使用）
    var draggingIndex by remember { mutableStateOf<Int?>(null) }
    var dragOffset by remember { mutableFloatStateOf(0f) }
    var rowHeightPx by remember { mutableFloatStateOf(0f) }
    val density = LocalDensity.current
    val gapPx = with(density) { 6.dp.toPx() }

    fun toggle(id: String) {
        picked = if (id in picked) picked.filter { it != id } else picked + id
    }

    val keyword = query.trim()
    val visible = allItems.filter {
        keyword.isEmpty() ||
            it.name.contains(keyword, ignoreCase = true) ||
            it.note.contains(keyword, ignoreCase = true)
    }
    val grouped: List<Pair<String, List<EngineTask>>> = visible
        .groupBy { it.group.ifBlank { "任务" } }
        .toList()

    AlertDialog(
        shape = RoundedCornerShape(RADIUS_CARD.dp),
        containerColor = MaterialTheme.colorScheme.surface,
        onDismissRequest = onDismiss,
        title = {
            Column {
                Text("${GAME_NAMES[game] ?: game} · 选子任务")
                Text(
                    when {
                        capability == null -> "正在读取引擎能力…"
                        capability.fromEngine -> capability.detail
                        else -> capability.detail.ifBlank { "以下是默认清单" }
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = if (capability?.fromEngine == true) {
                        MaterialTheme.colorScheme.onSurfaceVariant
                    } else {
                        MaterialTheme.colorScheme.error
                    },
                )
            }
        },
        text = {
            Column(Modifier.height(500.dp).fillMaxWidth()) {
                if (allItems.isEmpty()) {
                    Text("没有可选项", style = MaterialTheme.typography.bodyMedium)
                    return@Column
                }

                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "已选 ${picked.size} / ${allItems.size} 项",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(
                        onClick = { picked = allItems.map { it.id } },
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp),
                    ) { Text("全选", fontSize = 13.sp) }
                    TextButton(
                        onClick = { picked = emptyList() },
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp),
                    ) { Text("清空", fontSize = 13.sp) }
                }

                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    singleLine = true,
                    placeholder = { Text("搜索任务（名称或说明）", fontSize = 13.sp) },
                    modifier = Modifier.fillMaxWidth().padding(bottom = 4.dp),
                )

                if (game == "starrail") {
                    Text(
                        if (picked.isEmpty()) {
                            "还没选。不选任何一项 = 不会执行任何星铁任务（开始前会把三月七的完整运行开关全部关闭并拒绝启动）。顺序由三月七自己决定。"
                        } else {
                            "打勾的才会执行；勾选子项（如兑换码）会自动带上它的总开关（如日常领奖）。顺序由三月七自己决定。"
                        },
                        style = MaterialTheme.typography.labelSmall,
                        color = if (picked.isEmpty()) MaterialTheme.colorScheme.error
                        else MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(bottom = 4.dp),
                    )
                } else if (picked.isNotEmpty() && picked.size > 1) {
                    Text(
                        "长按下方「已选」里的条目可拖动排序",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.padding(bottom = 4.dp),
                    )
                }

                // -------- 已选（仅保留顺序的游戏显示，可拖动排序） --------
                if (orderMatters && picked.isNotEmpty()) {
                    Column(
                        Modifier
                            .fillMaxWidth()
                            .heightIn(max = 140.dp)
                            .clipToBounds()
                            .verticalScroll(rememberScrollState())
                            .padding(vertical = 2.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        picked.forEachIndexed { index, id ->
                            val from = draggingIndex
                            val target = if (from == null || rowHeightPx <= 0f) from
                            else (from + (dragOffset / rowHeightPx).roundToInt())
                                .coerceIn(0, picked.lastIndex)
                            val neighborOffset = when {
                                from == null || target == null -> 0f
                                index in (from + 1)..target -> -rowHeightPx
                                index in target until from -> rowHeightPx
                                else -> 0f
                            }
                            val animatedNeighbor by animateFloatAsState(
                                targetValue = if (from == null) 0f else neighborOffset,
                                label = "task-shift",
                            )
                            val translation = if (index == from) dragOffset else animatedNeighbor
                            val lifted = index == from

                            PickedTaskRow(
                                order = index + 1,
                                name = byId[id]?.name ?: id,
                                note = byId[id]?.note ?: "",
                                onRemove = { picked = picked.filterIndexed { i, _ -> i != index } },
                                modifier = Modifier
                                    .zIndex(if (lifted) 1f else 0f)
                                    .graphicsLayer {
                                        translationY = translation
                                        val sc = if (lifted) 1.02f else 1f
                                        scaleX = sc; scaleY = sc
                                        if (lifted) shadowElevation = 10f
                                    }
                                    .onGloballyPositioned { c ->
                                        if (rowHeightPx <= 0f) rowHeightPx = c.size.height + gapPx
                                    }
                                    .pointerInput(id, index, picked.size) {
                                        detectDragGesturesAfterLongPress(
                                            onDragStart = { draggingIndex = index; dragOffset = 0f },
                                            onDrag = { change, amount ->
                                                change.consume(); dragOffset += amount.y
                                            },
                                            onDragEnd = {
                                                val start = draggingIndex
                                                if (start != null && rowHeightPx > 0f) {
                                                    val to = (start + (dragOffset / rowHeightPx).roundToInt())
                                                        .coerceIn(0, picked.lastIndex)
                                                    if (to != start) {
                                                        picked = picked.toMutableList().also {
                                                            val moved = it.removeAt(start)
                                                            it.add(to, moved)
                                                        }
                                                    }
                                                }
                                                draggingIndex = null; dragOffset = 0f
                                            },
                                            onDragCancel = { draggingIndex = null; dragOffset = 0f },
                                        )
                                    },
                            )
                        }
                    }
                    HorizontalDivider(
                        Modifier.padding(vertical = 6.dp),
                        color = MaterialTheme.colorScheme.outline.copy(alpha = 0.4f),
                    )
                }

                // -------- 分组勾选清单（三个游戏统一） --------
                if (grouped.isEmpty()) {
                    Text(
                        "没有匹配「$keyword」的任务",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(vertical = 12.dp),
                    )
                } else {
                    LazyColumn(Modifier.weight(1f)) {
                        grouped.forEach { (groupName, items) ->
                            item(key = "g:$groupName") {
                                val chosen = items.count { it.id in picked }
                                val allOn = chosen == items.size
                                Row(
                                    Modifier.fillMaxWidth().padding(top = 6.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        groupName,
                                        style = MaterialTheme.typography.labelLarge,
                                        fontWeight = FontWeight.Bold,
                                        modifier = Modifier.weight(1f),
                                    )
                                    Text(
                                        "$chosen/${items.size}",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                    TextButton(
                                        onClick = {
                                            val ids = items.map { it.id }
                                            picked = if (allOn) picked.filter { it !in ids }
                                            else picked + ids.filter { it !in picked }
                                        },
                                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 0.dp),
                                    ) { Text(if (allOn) "取消本组" else "全选本组", fontSize = 12.sp) }
                                    TextButton(
                                        onClick = {
                                            collapsed = if (groupName in collapsed) collapsed - groupName
                                            else collapsed + groupName
                                        },
                                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 0.dp),
                                    ) { Text(if (groupName in collapsed) "展开" else "收起", fontSize = 12.sp) }
                                }
                            }
                            if (groupName !in collapsed) {
                                items(items, key = { it.id }) { item ->
                                    val checked = item.id in picked
                                    Row(
                                        Modifier
                                            .fillMaxWidth()
                                            .clip(RoundedCornerShape(8.dp))
                                            .clickable(
                                                interactionSource = remember { MutableInteractionSource() },
                                                indication = ripple(),
                                            ) { toggle(item.id) }
                                            .padding(vertical = 2.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        Checkbox(
                                            checked = checked,
                                            onCheckedChange = { toggle(item.id) },
                                        )
                                        Column(Modifier.weight(1f).padding(end = 6.dp)) {
                                            Text(
                                                item.name,
                                                style = MaterialTheme.typography.bodyMedium,
                                                maxLines = 2,
                                                overflow = TextOverflow.Ellipsis,
                                            )
                                            if (item.note.isNotBlank()) {
                                                Text(
                                                    item.note,
                                                    style = MaterialTheme.typography.labelSmall,
                                                    color = if (item.note.contains("不能") || item.note.contains("失败")) {
                                                        MaterialTheme.colorScheme.error
                                                    } else {
                                                        MaterialTheme.colorScheme.onSurfaceVariant
                                                    },
                                                    maxLines = 2,
                                                    overflow = TextOverflow.Ellipsis,
                                                )
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            CandyButton(
                text = "保存",
                onClick = { onConfirm(picked) },
                kind = CandyKind.Primary,
                contentPadding = PaddingValues(horizontal = 20.dp, vertical = 8.dp),
                fontSize = 14.sp,
            )
        },
        dismissButton = {
            CandyButton(
                text = "取消",
                onClick = onDismiss,
                kind = CandyKind.Ghost,
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                fontSize = 13.sp,
            )
        },
    )
}
