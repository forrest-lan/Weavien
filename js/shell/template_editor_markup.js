export const TEMPLATE_EDITOR_MARKUP = `<section class="ai-template-manager" hidden aria-label="提示词模板管理">
        <div class="ai-template-manager-head">
          <strong>提示词模板</strong>
          <div><button type="button" data-template-action="new">+ 新建</button><button type="button" data-template-action="close">关闭</button></div>
        </div>
        <div class="ai-template-manager-body">
          <div class="ai-template-list"></div>
          <form class="ai-template-form" hidden>
            <input type="hidden" name="template_id">
            <label>名称<input name="name" maxlength="80" required></label>
            <label>说明<input name="description" maxlength="160"></label>
            <label>提示词<textarea name="prompt" rows="8" required placeholder="可使用 {{selection}}、{{nearby}}、{{document}}、{{instruction}}"></textarea></label>
            <div class="ai-template-variables">变量：{{selection}} 选区 · {{nearby}} 附近上下文 · {{document}} 全文 · {{instruction}} 补充要求</div>
            <label>默认作用范围<select name="scope"><option value="selection">选区</option><option value="document">全文</option><option value="auto">自动</option></select></label>
            <label>无选区时<select name="without_selection"><option value="">按作用范围（自动时读取全文）</option><option value="preceding">只读取光标前文，用于续写</option></select></label>
            <label>结果用途<select name="result_mode"><option value="reference">仅供参考</option><option value="replace">替换目标文字</option><option value="insert">插入光标处</option></select></label>
            <fieldset><legend>上下文</legend>
              <label><input type="checkbox" name="use_nearby" checked> 选区任务允许读取附近上下文</label>
            </fieldset>
            <div class="ai-template-form-actions">
              <button type="button" data-template-action="delete">删除</button><span></span>
              <button type="button" data-template-action="cancel">取消</button><button type="submit">保存</button>
            </div>
          </form>
        </div>
      </section>`;
