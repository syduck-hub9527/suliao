<template>
  <el-tooltip
    content="按牌号、别名或现场问题检索 21 项助剂"
    placement="bottom"
    :show-after="350"
    :hide-after="0"
  >
    <el-button tag="a" href="/additives" class="entry-button" round>
      <svg class="entry-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <path d="M12 2.6l1.86 4.5 4.5 1.86-4.5 1.86L12 15.32l-1.86-4.5-4.5-1.86 4.5-1.86L12 2.6zm6.4 10.4l.98 2.36 2.36.98-2.36.98-.98 2.36-.98-2.36-2.36-.98 2.36-.98.98-2.36zM5.2 15.1l.78 1.88 1.88.78-1.88.78-.78 1.88-.78-1.88-1.88-.78 1.88-.78.78-1.88z"/>
      </svg>
      <span>助剂速查</span>
    </el-button>
  </el-tooltip>
</template>

<script setup>
import { ElButton } from 'element-plus/es/components/button/index.mjs';
import { ElTooltip } from 'element-plus/es/components/tooltip/index.mjs';
import 'element-plus/es/components/button/style/css.mjs';
import 'element-plus/es/components/tooltip/style/css.mjs';
</script>
