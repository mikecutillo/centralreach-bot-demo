/**
 * triageButton — a Lightning Web Component for the Account record page.
 *
 * Flow:
 *   1. User clicks "Triage with AI" on an Account record
 *   2. LWC wires the Account's Name field via @wire(getRecord)
 *   3. LWC calls TriageBotCallout.triageAccount(accountName)
 *   4. Apex makes the HTTP callout to centralreach-bot-demo.vercel.app/api/triage
 *   5. Response is parsed into structured display: risk scores + proposed writes
 *
 * Note: LWC cannot make external HTTP calls directly due to Salesforce CSP.
 * The Apex callout is the standard bridge pattern.
 */

import { LightningElement, api, wire } from 'lwc';
import { getRecord, getFieldValue } from 'lightning/uiRecordApi';
import { ShowToastEvent } from 'lightning/platformShowToastEvent';

import ACCOUNT_NAME_FIELD from '@salesforce/schema/Account.Name';
import triageAccount from '@salesforce/apex/TriageBotCallout.triageAccount';

const STATE_IDLE = 'idle';
const STATE_LOADING = 'loading';
const STATE_RESULT = 'result';
const STATE_ERROR = 'error';

export default class TriageButton extends LightningElement {

    @api recordId;  // Auto-injected by Lightning App Builder on Account record pages

    state = STATE_IDLE;
    result = null;
    errorMessage = '';

    @wire(getRecord, { recordId: '$recordId', fields: [ACCOUNT_NAME_FIELD] })
    account;

    get accountName() {
        return getFieldValue(this.account.data, ACCOUNT_NAME_FIELD);
    }

    get isIdle() { return this.state === STATE_IDLE; }
    get isLoading() { return this.state === STATE_LOADING; }
    get hasResult() { return this.state === STATE_RESULT && this.result; }
    get hasError() { return this.state === STATE_ERROR; }

    async handleTriage() {
        const name = this.accountName;
        if (!name) {
            this.errorMessage = 'Could not read Account Name from record';
            this.state = STATE_ERROR;
            return;
        }

        this.state = STATE_LOADING;
        try {
            const rawJson = await triageAccount({ accountName: name });
            const parsed = JSON.parse(rawJson);

            // Enrich risk scores for template rendering
            if (parsed.risk_scores) {
                parsed.risk_scores = parsed.risk_scores.map(rs => ({
                    ...rs,
                    confidencePct: Math.round((rs.confidence || 0) * 100),
                    revenueAtRiskFormatted: this._formatMoney(rs.revenue_at_risk || 0)
                }));
            }

            this.result = parsed;
            this.state = STATE_RESULT;
        } catch (err) {
            this.errorMessage = err.body?.message || err.message || 'Unknown error';
            this.state = STATE_ERROR;
            this.dispatchEvent(new ShowToastEvent({
                title: 'Triage failed',
                message: this.errorMessage,
                variant: 'error'
            }));
        }
    }

    reset() {
        this.state = STATE_IDLE;
        this.result = null;
        this.errorMessage = '';
    }

    _formatMoney(n) {
        if (!n) return '0';
        return Math.round(n).toLocaleString();
    }
}
